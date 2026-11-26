"""البيانات الافتراضية عند أول تشغيل (تعمل على أي نمط عبر Repository)."""
from __future__ import annotations

from ..data.base import Repository
from ..data.ops import Batch
from .security import hash_password


def is_initialized(repo: Repository) -> bool:
    return repo.count("currencies") > 0


def seed_defaults(repo: Repository, admin_username: str | None = None,
                  admin_password: str | None = None, company_name: str = "") -> None:
    """يُنشئ العملات والفئات الافتراضية. المستخدم المدير يُنشأ هنا في المحلي والشبكي فقط،
    وفي المستضاف يُنشئه مثبّت الخادم (install.php)."""
    if is_initialized(repo):
        return
    b = Batch()
    b.insert("currencies", {"code": "IQD", "name": "دينار عراقي", "symbol": "د.ع", "rate": 1,
                            "decimals": 0, "is_main": True, "is_preferred": True})
    b.insert("currencies", {"code": "USD", "name": "دولار أمريكي", "symbol": "$", "rate": 1480,
                            "decimals": 2, "is_main": False, "is_preferred": False})
    b.insert("taxes", {"name": "ضريبة الإيجار", "pct": 0})
    for n in ("شقة", "محل", "قاعة", "مكتب", "شقة مفروشة"):
        b.insert("unit_types", {"name": n})
    for n in ("الأرضي", "الأول", "الثاني", "الثالث"):
        b.insert("floors", {"name": n})
    for n, k in (("كهرباء", "expense"), ("ماء", "expense"), ("صيانة", "expense"), ("رواتب", "expense"),
                 ("خدمات", "expense"), ("سحوبات الملاك", "owner")):
        b.insert("expense_categories", {"name": n, "kind": k})
    b.insert("settings", {"k": "owners_mode", "v": "single"})
    b.insert("settings", {"k": "approval_threshold", "v": "0"})
    b.insert("settings", {"k": "default_grace_days", "v": "5"})
    b.insert("settings", {"k": "late_fee_enabled", "v": "0"})
    b.insert("settings", {"k": "company_name", "v": company_name})
    b.insert("settings", {"k": "language", "v": "ar"})
    b.insert("settings", {"k": "digits", "v": "latin"})
    b.insert("settings", {"k": "theme", "v": "color"})
    if repo.mode != "hosted" and admin_username and admin_password:
        b.insert("users", {"username": admin_username, "password_hash": hash_password(admin_password),
                           "full_name": admin_username, "role": "admin", "active": True})
    repo.batch(b)
