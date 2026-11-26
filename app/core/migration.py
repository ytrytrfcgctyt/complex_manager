"""نقل البيانات (اختياري) عند تبديل نمط الاتصال: محلي ⇄ شبكي ⇄ مستضاف.

- الأرقام التلقائية تختلف بين القواعد، فتُعاد بناء المعرّفات مع جدول مطابقة (قديم ← جديد).
- في SQLite وSQL Server تُكتب كل البيانات في دفعة واحدة (ذرية: ينجح كله أو يتراجع كله).
- في المستضاف تُرسَل على دفعات، فإن فشل شيء تُحذف السجلات المدرجة (أفضل جهد)، ويمكن الاستئناف.
- الفروع تُدمج في كيان واحد مع حفظ اسم الفرع القديم في الملاحظة.
- المرفقات تُنقل وتُتحقق ببصمة SHA-256.
- نسخة احتياطية قبل البدء مسؤولية المُستدعي (الواجهة تفرضها ولا تسمح بتعطيلها).
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from typing import Callable

from ..data import schema
from ..data.base import Repository
from ..data.errors import ValidationError
from ..data.ops import Batch

LOOKUP_KEYS = {"currencies": "code", "taxes": "name", "unit_types": "name", "floors": "name",
               "expense_categories": "name"}
BUSINESS_CHECK = ("complexes", "buildings", "units", "tenants", "contracts", "vouchers")
SKIP = set(schema.SYSTEM_TABLES) | {"settings", "branches", "users", "attachments"}
CHUNK = 200


@dataclass
class Report:
    copied: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    files_ok: int = 0
    files_failed: int = 0
    warnings: list = field(default_factory=list)


def order_tables() -> list[str]:
    """ترتيب طبوغرافي: الجداول المرجوعة أولاً."""
    names = [t for t in schema.TABLES if t not in SKIP]
    deps = {t: {c.fk for c in schema.TABLES[t].cols if c.fk and c.fk != t and c.fk in names} for t in names}
    out, seen = [], set()

    def visit(t):
        if t in seen:
            return
        seen.add(t)
        for d in sorted(deps[t]):
            visit(d)
        out.append(t)
    for t in names:
        visit(t)
    return out


def check_target_empty(dst: Repository):
    for t in BUSINESS_CHECK:
        if dst.count(t):
            raise ValidationError(f"قاعدة الهدف ليست فارغة ({t}). ابدأ بقاعدة فارغة أو استعمل الدمج اليدوي.")


def migrate(src: Repository, dst: Repository, include_attachments: bool = True,
            target_branch_id: int | None = None, progress: Callable[[str, int, int], None] | None = None,
            state_path: str | None = None) -> Report:
    check_target_empty(dst)
    rep = Report()
    progress = progress or (lambda *_: None)
    id_map: dict[str, dict[int, object]] = {}
    inserted: list[tuple[str, int]] = []
    done_tables: set[str] = set()

    if state_path and os.path.exists(state_path):          # استئناف بعد انقطاع
        st = json.load(open(state_path, encoding="utf-8"))
        id_map = {t: {int(k): v for k, v in m.items()} for t, m in st["map"].items()}
        done_tables = set(st["done"])
        inserted = [tuple(x) for x in st["inserted"]]

    def save_state():
        if state_path:
            json.dump({"map": id_map, "done": sorted(done_tables), "inserted": inserted},
                      open(state_path, "w", encoding="utf-8"))

    # ----- المستخدمون: لا تُنقل كلمات المرور من/إلى المستضاف، ولا إلى المحلي
    dst_users = dst.select("users", order="id", limit=1)
    admin_id = dst_users[0]["id"] if dst_users else None
    id_map["users"] = {}
    if dst.mode in ("hosted", "local") or src.mode == "hosted":
        for u in src.select("users"):
            id_map["users"][u["id"]] = admin_id
        if src.mode == "network" and dst.mode != "network":
            rep.warnings.append("المستخدمون لم يُنقلوا؛ نُسبت الحركات إلى حساب المدير في الهدف")
    else:
        # محلي ← شبكي أو شبكي ← شبكي: ننقل الحسابات مع كلمات مرورها المشفّرة
        b = Batch()
        us = src.select("users", order="id")
        refs = [b.insert("users", {k: v for k, v in u.items() if k not in ("id", "version", "branch_id")})
                for u in us if u["username"] not in {x["username"] for x in dst.select("users")}]
        if refs:
            res = dst.batch(b)
            for u, new in zip([u for u in us if u["username"] not in {x["username"] for x in dst.select("users")} or True][:len(res)], res):
                id_map["users"][u["id"]] = new
        for u in dst.select("users"):
            for su in us:
                if su["username"] == u["username"]:
                    id_map["users"][su["id"]] = u["id"]

    # ----- الفروع
    branch_names = {b["id"]: b["name"] for b in src.select("branches")} if src.supports_branches else {}
    dst_branch = None
    if dst.supports_branches:
        dst_branch = target_branch_id
        if dst_branch is None:
            bs = dst.select("branches", limit=1)
            dst_branch = bs[0]["id"] if bs else dst.insert("branches", {"name": "الرئيسي"})
    elif branch_names:
        rep.warnings.append("سيتم دمج الفروع في كيان واحد، وحُفظت أسماؤها في الملاحظات")

    tables = order_tables()
    total = sum(src.count(t) for t in tables)
    done_rows = 0
    atomic = dst.mode != "hosted"
    big = Batch() if atomic else None
    big_meta: list[tuple[str, int]] = []   # (table, old_id) لكل عملية في الدفعة الكبيرة

    def ref_for(table, old):
        if old is None:
            return None
        m = id_map.get(table, {})
        if old not in m:
            raise ValidationError(f"مرجع مفقود: {table}#{old}")
        return m[old]

    try:
        for t in tables:
            if t in done_tables:
                continue
            tdef = schema.TABLES[t]
            rows = src.select(t, order="id")
            id_map.setdefault(t, {})
            key = LOOKUP_KEYS.get(t)
            existing = {r[key]: r for r in dst.select(t)} if key else {}
            for i in range(0, len(rows), CHUNK):
                chunk = rows[i:i + CHUNK]
                b = big if atomic else Batch()
                meta = []
                for r in chunk:
                    if key and r[key] in existing:                   # جدول مرجعي موجود (عملة، طابق...)
                        id_map[t][r["id"]] = existing[r[key]]["id"]
                        if t == "currencies":
                            dst.update("currencies", existing[r[key]]["id"],
                                       {"rate": r["rate"], "decimals": r["decimals"], "is_main": r["is_main"],
                                        "is_preferred": r["is_preferred"]})
                        continue
                    data = {}
                    for c in tdef.cols:
                        if c.name == "version":
                            continue
                        v = r[c.name]
                        if c.fk and c.name != "branch_id":
                            v = ref_for(c.fk if c.fk != t else t, v) if v is not None else None
                        data[c.name] = v
                    if "branch_id" in data:
                        if dst_branch is not None:
                            data["branch_id"] = dst_branch
                        else:
                            if "note" in data and r.get("branch_id") in branch_names:
                                tag = f"[فرع: {branch_names[r['branch_id']]}]"
                                data["note"] = f"{data['note']} {tag}".strip() if data["note"] else tag
                            data["branch_id"] = None
                    if "collector_id" in data and data["collector_id"] is None:
                        pass
                    meta.append((t, r["id"]))
                    ref = b.insert(t, data)
                    if atomic:
                        big_meta.append((t, r["id"]))
                        id_map[t][r["id"]] = ref
                if not atomic and len(b):
                    res = dst.batch(b)
                    for (tt, old), new in zip(meta, res):
                        id_map[tt][old] = new
                        inserted.append((tt, new))
                    save_state()
                done_rows += len(chunk)
                rep.copied[t] = rep.copied.get(t, 0) + len(chunk)
                progress("records", done_rows, total)
            if not atomic:
                done_tables.add(t)
                save_state()

        if atomic and len(big):
            res = dst.batch(big)
            real = {}
            for (tt, old), new in zip(big_meta, res):
                real[(tt, old)] = new
            for tt, m in id_map.items():
                for old, v in list(m.items()):
                    if isinstance(v, str) and v.startswith("$ref:"):
                        m[old] = res[int(v[5:])]

        # ----- المرفقات
        if include_attachments:
            atts = src.select("attachments", order="id")
            for n, a in enumerate(atts, 1):
                try:
                    data = src.get_file(a["path"])
                    path, digest = dst.put_file(a["filename"], data)
                    if a.get("sha256") and digest != a["sha256"]:
                        raise ValidationError("بصمة الملف لا تطابق")
                    owner_map = {"tenant": "tenants", "contract": "contracts", "unit": "units",
                                 "maintenance": "maintenance", "voucher": "vouchers"}
                    owner = id_map.get(owner_map.get(a["owner_type"], ""), {}).get(a["owner_id"], a["owner_id"])
                    dst.insert("attachments", {"owner_type": a["owner_type"], "owner_id": owner,
                                               "filename": a["filename"], "sha256": digest, "path": path,
                                               "size": len(data)})
                    rep.files_ok += 1
                except Exception as e:  # ملف مفقود لا يوقف النقل، لكنه يظهر في التقرير
                    rep.files_failed += 1
                    rep.errors.append(f"{a['filename']}: {e}")
                progress("files", n, len(atts))

        # ----- الإعدادات وعدّادات الترقيم
        have = {s["k"]: s for s in dst.select("settings")}
        for s in src.select("settings"):
            if s["k"] == "schema_version":
                continue
            if s["k"] in have:
                dst.update("settings", have[s["k"]]["id"], {"v": s["v"]})
            else:
                dst.insert("settings", {"k": s["k"], "v": s["v"]})
        have_seq = {s["name"]: s for s in dst.select("sequences")}
        for s in src.select("sequences"):
            if s["name"] in have_seq:
                dst.update("sequences", have_seq[s["name"]]["id"], {"value": s["value"]})
            else:
                dst.insert("sequences", {"name": s["name"], "value": s["value"]})
    except Exception:
        if not atomic:                                    # تراجع بأفضل جهد في المستضاف
            for t, i in reversed(inserted):
                try:
                    dst.delete(t, i)
                except Exception:
                    pass
            if state_path and os.path.exists(state_path):
                os.remove(state_path)
        raise
    if state_path and os.path.exists(state_path):
        os.remove(state_path)
    return rep
