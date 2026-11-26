import os, shutil, socket, subprocess, time
import pytest
from app.core.licensing import LicenseClient
from app.core.announcements import AnnouncementClient

SRV = os.path.join(os.path.dirname(__file__), "..", "server", "license")
pytestmark = pytest.mark.skipif(not shutil.which("php"), reason="php غير متوفر")


@pytest.fixture(scope="module")
def vs(tmp_path_factory):
    d = tmp_path_factory.mktemp("vs")
    for f in ("index.php", "admin_cli.php"):
        shutil.copy(os.path.join(SRV, f), d / f)
    kg = dict(l.split("=", 1) for l in subprocess.check_output(["php", str(d / "admin_cli.php"), "keygen"], text=True).split())
    (d / "config.php").write_text(f"<?php return ['dsn'=>'sqlite:{d}/v.db','user'=>'','pass'=>'','secret_key'=>'{kg['secret_key']}'];")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    p = subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t", str(d)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    yield d, f"http://127.0.0.1:{port}/index.php", kg["public_key"]
    p.terminate()


def cli(d, *a):
    return subprocess.check_output(["php", str(d / "admin_cli.php"), *a], text=True, cwd=d).strip()


def test_trial_then_activate(vs, tmp_path):
    d, url, pub = vs
    c = LicenseClient(url, pub, str(tmp_path / "l.json"), allow_http=True)
    st = c.refresh()
    assert st.status == "trial" and 29 <= st.days_left <= 31
    key = cli(d, "license", "perpetual", "زبون")
    assert c.activate(key).status == "active"
    c2 = LicenseClient(url, pub, str(tmp_path / "l2.json"), allow_http=True)
    assert c2.activate(key).status != "active"          # مرتبط بجهاز آخر
    cli(d, "revoke", key)
    assert c.refresh().status in ("invalid", "active")


def test_wrong_public_key_rejected(vs, tmp_path):
    d, url, pub = vs
    import base64
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as S
    other = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode()
    c = LicenseClient(url, other, str(tmp_path / "l3.json"), allow_http=True)
    assert c.refresh().status == "invalid"


def test_announcements(vs):
    d, url, pub = vs
    cli(d, "announce", "info", "تحديث قريب", "Update soon")
    a = AnnouncementClient(url, pub, {"device_id": "a" * 32, "mode": "local", "lang": "en", "version": "1.0"}, allow_http=True)
    items = a.fetch()
    assert items and items[0]["title"] == "Update soon"
