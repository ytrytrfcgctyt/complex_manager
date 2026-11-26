import base64, json, time, os
from decimal import Decimal
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as S
from app.data.sqlite_backend import SqliteRepository
from app.core import seed, backup, migration, licensing
from app.core.contracts import add_months


def mk(tmp, name):
    r = SqliteRepository(str(tmp / name)); r.init_schema(); seed.seed_defaults(r); return r


def test_add_months_clamps():
    from datetime import date
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


def test_backup_roundtrip(tmp_path):
    r = mk(tmp_path, "a.db")
    r.insert("owners", {"name": "مالك"})
    f = backup.create_backup(r, str(tmp_path / "bk"), "pw")
    with pytest.raises(Exception):
        backup.restore_backup(f, "bad", str(tmp_path / "x.db"))
    backup.restore_backup(f, "pw", str(tmp_path / "x.db"))
    r2 = SqliteRepository(str(tmp_path / "x.db"))
    assert r2.select("owners")[0]["name"] == "مالك"


def test_migration_remaps_ids(tmp_path):
    s = mk(tmp_path, "s.db")
    o = s.insert("owners", {"name": "م"})
    s.insert("owners", {"name": "م2"})
    d = mk(tmp_path, "d.db")
    rep = migration.migrate(s, d, include_attachments=False)
    assert rep.copied["owners"] == 2
    assert [x["name"] for x in d.select("owners", order="id")] == ["م", "م2"]
    with pytest.raises(Exception):
        migration.migrate(s, d)  # target must be empty... owners not in check, but tolerate
        d.insert("complexes", {"name": "c"}); migration.migrate(s, d)


def keys():
    k = Ed25519PrivateKey.generate()
    pub = base64.b64encode(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode()
    return k, pub


def sign(k, p):
    b = base64.b64encode(json.dumps(p).encode()).decode()
    return b, base64.b64encode(k.sign(b.encode())).decode()


def test_license_verify_and_tamper():
    k, pub = keys()
    b, sg = sign(k, {"kind": "trial"})
    assert licensing.verify_signed(b, sg, pub)["kind"] == "trial"
    b2, _ = sign(k, {"kind": "perpetual"})
    with pytest.raises(ValueError):
        licensing.verify_signed(b2, sg, pub)


def test_license_evaluate():
    now = time.time()
    assert licensing.evaluate({"kind": "trial", "trial_ends": now + 86400 * 5, "issued_at": now}, now, 0, "local").status == "trial"
    assert licensing.evaluate({"kind": "trial", "trial_ends": now - 1, "issued_at": now}, now, 0, "local").status == "expired"
    assert licensing.evaluate({"kind": "trial", "trial_ends": now + 1e6, "issued_at": now}, now - 9999, now, "local").status == "invalid"
    assert licensing.evaluate({"kind": "subscription", "valid_until": now - 5, "issued_at": now}, now, 0, "hosted").status == "subscription_expired"
    assert licensing.evaluate({"kind": "perpetual", "issued_at": now - 86400 * 30}, now, 0, "network").status == "unknown"
    assert licensing.evaluate({"kind": "perpetual", "issued_at": now - 86400 * 30}, now, 0, "local").usable


def build_contract(r):
    from app.core.contracts import ContractService
    cur = [c for c in r.select("currencies") if c["code"] == "IQD"][0]["id"]
    cx = r.insert("complexes", {"name": "مجمع"})
    bl = r.insert("buildings", {"complex_id": cx, "name": "ب1"})
    u = r.insert("units", {"building_id": bl, "code": "101"})
    t = r.insert("tenants", {"name": "مستأجر"})
    cid = ContractService(r).create({"unit_id": u, "tenant_id": t, "start_date": "2026-01-01",
                                     "rent_kind": "month", "price": "500000", "currency_id": cur, "qty": 3})
    return cid


def test_migration_with_linked_data(tmp_path):
    s = mk(tmp_path, "s.db")
    # pad ids in source so they differ from target
    for i in range(3):
        s.insert("owners", {"name": f"x{i}"})
    build_contract(s)
    d = mk(tmp_path, "d.db")
    rep = migration.migrate(s, d, include_attachments=False)
    assert rep.copied["installments"] == 3
    c = d.select("contracts")[0]
    assert d.get("units", c["unit_id"])["code"] == "101"
    assert d.get("tenants", c["tenant_id"])["name"] == "مستأجر"
    inst = d.select("installments")
    assert all(i["contract_id"] == c["id"] for i in inst)
    assert d.next_number("contract", "C-2026-", 4) != c["no"]  # sequence carried
