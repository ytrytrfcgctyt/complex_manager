"""الأمان: كلمات المرور، توقيع الطلبات، قفل الحساب، مصفوفة الصلاحيات."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta

from ..data import schema
from ..data.errors import AccountLocked, AuthError, PermissionDenied

MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 15, 8, 1


# ------------------------------------------------------------------ كلمات المرور
def hash_password(password: str) -> str:
    """Argon2id إن توفّرت المكتبة، وإلا scrypt (مكتبة بايثون القياسية)."""
    if len(password) < 4:
        raise ValueError("كلمة المرور أقصر من 4 أحرف")
    try:
        from argon2 import PasswordHasher  # type: ignore
        return PasswordHasher().hash(password)
    except ImportError:
        salt = os.urandom(16)
        dk = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
                            maxmem=128 * 1024 * 1024, dklen=32)
        return "scrypt${}${}${}${}${}".format(
            SCRYPT_N, SCRYPT_R, SCRYPT_P,
            base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith("$argon2"):
        try:
            from argon2 import PasswordHasher  # type: ignore
            return PasswordHasher().verify(stored, password)
        except Exception:
            return False
    if stored.startswith("scrypt$"):
        try:
            _, n, r, p, salt, dk = stored.split("$")
            calc = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r),
                                  p=int(p), maxmem=128 * 1024 * 1024, dklen=32)
            return hmac.compare_digest(calc, base64.b64decode(dk))
        except Exception:
            return False
    return False


# ------------------------------------------------------------------ توقيع الطلبات (النمط المستضاف)
def sign_request(secret: str, ts: str, nonce: str, body: bytes) -> str:
    digest = hashlib.sha256(body).hexdigest()
    msg = f"{ts}\n{nonce}\n{digest}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def new_nonce() -> str:
    return secrets.token_hex(12)


# ------------------------------------------------------------------ تسجيل الدخول (الشبكي والمحلي)
def login(repo, username: str, password: str) -> dict:
    """يتحقق من المستخدم ويطبّق القفل بعد المحاولات الفاشلة."""
    rows = repo.select("users", {"username": username}, limit=1)
    if not rows or not rows[0]["active"]:
        # زمن ثابت تقريباً حتى لا يُكشف وجود الحساب
        verify_password(password, "scrypt$32768$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
        raise AuthError("بيانات الدخول غير صحيحة")
    u = rows[0]
    now = datetime.now()
    if u.get("locked_until"):
        until = datetime.strptime(u["locked_until"][:19], "%Y-%m-%d %H:%M:%S")
        if until > now:
            raise AccountLocked("الحساب مقفل مؤقتاً", until=u["locked_until"])
    if verify_password(password, u["password_hash"]):
        if u["failed_attempts"] or u.get("locked_until"):
            repo.update("users", u["id"], {"failed_attempts": 0, "locked_until": None})
        return {k: u[k] for k in ("id", "username", "full_name", "role", "branch_id", "language")}
    failed = int(u["failed_attempts"] or 0) + 1
    data = {"failed_attempts": failed}
    if failed >= MAX_FAILED_ATTEMPTS:
        data = {"failed_attempts": 0,
                "locked_until": (now + timedelta(minutes=LOCK_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")}
    repo.update("users", u["id"], data)
    raise AuthError("بيانات الدخول غير صحيحة", remaining=max(0, MAX_FAILED_ATTEMPTS - failed))


# ------------------------------------------------------------------ الصلاحيات
# r قراءة · c إضافة · u تعديل · a اعتماد · d حذف نهائي (للمدير فقط)
ROLES = ("admin", "accountant", "employee", "collector")

_ALL_TABLES = list(schema.TABLES)
_FINANCE = ["vouchers", "payroll_lines", "owner_draws", "employees", "expense_categories",
            "periods", "cash_counts", "owners", "currencies", "taxes"]
_OPERATIONS = ["tenants", "contracts", "contract_amendments", "installments", "bookings",
               "attachments", "maintenance", "units", "unit_props"]
_NO_READ_FOR_STAFF = {"users", "audit_log", "settings"}


def permissions_matrix() -> dict[str, dict[str, str]]:
    m: dict[str, dict[str, str]] = {r: {} for r in ROLES}
    for t in _ALL_TABLES:
        m["admin"][t] = "rcuad"
        m["accountant"][t] = "r" if t not in _NO_READ_FOR_STAFF else ""
        m["employee"][t] = "r" if t not in _NO_READ_FOR_STAFF else ""
        m["collector"][t] = "r" if t in ("units", "tenants", "contracts", "installments", "vouchers",
                                         "currencies", "unit_types", "floors", "unit_groups",
                                         "complexes", "buildings", "bookings", "taxes") else ""
    for t in _FINANCE:
        m["accountant"][t] = "rcua"
    m["accountant"]["settings"] = "r"
    for t in _OPERATIONS:
        m["accountant"][t] = "rcu"
        m["employee"][t] = "rcu"
    m["employee"]["vouchers"] = "rc"          # يطلب فقط، والاعتماد للمحاسب أو المدير
    m["collector"]["vouchers"] = "rc"
    m["collector"]["installments"] = "ru"
    m["employee"]["installments"] = "ru"
    for t in ("complexes", "buildings", "unit_types", "floors", "unit_groups", "prop_defs", "branches"):
        m["accountant"][t] = "r"
    for r in ("accountant", "employee", "collector"):
        m[r]["sequences"] = "rcu"
        m[r]["change_log"] = "r"
        m[r]["audit_log"] = ""
    return m


_MATRIX = permissions_matrix()


def can(role: str, table: str, flag: str) -> bool:
    return flag in _MATRIX.get(role, {}).get(table, "")


def require(role: str, table: str, flag: str):
    if not can(role, table, flag):
        raise PermissionDenied(f"{role} لا يملك صلاحية ({flag}) على {table}")
