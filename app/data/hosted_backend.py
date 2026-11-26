"""الاتصال بخادم PHP عبر API مع مصادقة المستخدم ورموز الجلسات."""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import socket
import ssl
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from ..core import security
from . import ops as O
from .base import Repository
from .errors import (AccountLocked, AuthError, ConflictError, LicenseError, NotFound, OfflineError,
                     PermissionDenied, ValidationError)

_ERRORS = {"conflict": ConflictError, "permission": PermissionDenied, "auth": AuthError,
           "locked": AccountLocked, "validation": ValidationError, "not_found": NotFound,
           "subscription": LicenseError}

API_FOLDER = "complex_api"


def normalize_hosted_url(raw: str, api_folder: str = API_FOLDER) -> tuple[str, str]:
    """Accept a host/domain like Exchange settings and build its API URL."""
    value = (raw or "").strip()
    if not value:
        raise ValidationError("أدخل نطاق أو عنوان خادم الاستضافة")
    parsed = urlparse(value if "://" in value else "//" + value)
    if parsed.scheme and parsed.scheme.lower() not in ("http", "https"):
        raise ValidationError("استخدم عنوان HTTP أو HTTPS")
    host = parsed.hostname
    if not host or parsed.username or parsed.password:
        raise ValidationError("عنوان الخادم غير صالح")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValidationError("رقم منفذ الخادم غير صالح") from exc
    try:
        ip = ipaddress.ip_address(host)
        is_local = ip.is_loopback or ip.is_private or ip.is_link_local
        shown_host = f"[{host}]" if ip.version == 6 else host
    except ValueError:
        if host.lower() != "localhost" and (len(host) > 253 or not all(
                part and len(part) <= 63 and part[0].isalnum() and part[-1].isalnum()
                and all(ch.isalnum() or ch == "-" for ch in part)
                for part in host.rstrip(".").split("."))):
            raise ValidationError("أدخل اسم نطاق أو عنوان IP صحيحًا")
        is_local = host.lower() == "localhost" or host.lower().endswith(".localhost")
        shown_host = host.lower()
    authority = f"{shown_host}:{port}" if port else shown_host
    scheme = "http" if is_local else "https"
    # Preserve an explicitly entered API path, e.g. https://host/api.php or
    # https://host/complex_api/api.php. A bare host keeps the legacy folder.
    path = parsed.path.rstrip("/")
    if path:
        api_path = path if path.lower().endswith(".php") else f"{path}/api.php"
    else:
        folder = api_folder.strip("/") or API_FOLDER
        api_path = f"/{folder}/api.php" if folder else "/api.php"
    return f"{scheme}://{authority}{api_path}", authority


class HostedRepository(Repository):
    mode = "hosted"
    supports_branches = False
    supports_users = True

    def __init__(self, base_url: str, client_id: str | None = None, secret: str | None = None, timeout: float = 15,
                 pin_sha256: str | None = None, allow_http: bool = False):
        u = urlparse(base_url)
        local_http = False
        if allow_http and u.scheme == "http" and u.hostname:
            host = u.hostname.lower()
            try:
                addr = ipaddress.ip_address(host)
                local_http = addr.is_loopback or addr.is_private or addr.is_link_local
            except ValueError:
                local_http = host == "localhost"
        if not u.hostname or (u.scheme != "https" and not (allow_http and u.scheme == "http" and local_http)):
            raise ValidationError("النمط المستضاف يتطلب HTTPS")
        self.base_url = base_url
        self.client_id = client_id
        self.secret = secret
        self.timeout = timeout
        self.pin = pin_sha256.lower().replace(":", "") if pin_sha256 else None
        self._pin_checked = False
        self.token: str | None = None
        self.session_user: dict | None = None

    # ------------------------------------------------- النقل
    def _verify_pin(self):
        """تثبيت الشهادة (Certificate Pinning) على بصمة الشهادة SHA-256."""
        if not self.pin or self._pin_checked:
            return
        u = urlparse(self.base_url)
        ctx = ssl.create_default_context()
        try:
            with socket.create_connection((u.hostname, u.port or 443), timeout=self.timeout) as s:
                with ctx.wrap_socket(s, server_hostname=u.hostname) as ss:
                    der = ss.getpeercert(binary_form=True)
        except (OSError, ssl.SSLError) as e:
            raise OfflineError("تعذر الاتصال بالخادم") from e
        if hashlib.sha256(der).hexdigest() != self.pin:
            raise AuthError("بصمة شهادة الخادم لا تطابق المتوقع")
        self._pin_checked = True

    def _call(self, action: str, payload: dict | None = None, auth: bool = True) -> dict:
        self._verify_pin()
        body = O.dumps({"action": action, **(payload or {})}).encode()
        ts, nonce = str(int(time.time())), security.new_nonce()
        headers = {"Content-Type": "application/json"}
        # Legacy deployments can retain HMAC credentials; new installs use
        # HTTPS plus normal user login and need only the server URL.
        if self.client_id and self.secret:
            headers.update({"X-Client-Id": self.client_id, "X-Timestamp": ts,
                            "X-Nonce": nonce,
                            "X-Signature": security.sign_request(self.secret, ts, nonce, body)})
        if auth and self.token:
            headers["X-Token"] = self.token
        req = urllib.request.Request(self.base_url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            raw = e.read()
            if not raw:
                raise OfflineError(f"HTTP {e.code}") from e
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError) as e:
            raise OfflineError("لا يوجد اتصال بالإنترنت") from e
        try:
            data = json.loads(raw.decode() or "{}")
        except ValueError as e:
            raise OfflineError("رد غير صالح من الخادم") from e
        if not data.get("ok"):
            err = data.get("error") or {}
            cls = _ERRORS.get(err.get("code"), ValidationError)
            raise cls(err.get("message", "خطأ"), **{k: v for k, v in err.items() if k not in ("code", "message")})
        return data

    # ------------------------------------------------- الدخول
    def login(self, username: str, password: str) -> dict:
        data = self._call("login", {"username": username, "password": password}, auth=False)
        self.token = data["token"]
        self.session_user = data["user"]
        self.set_user(self.session_user["id"])
        return self.session_user

    def logout(self):
        if self.token:
            try:
                self._call("logout")
            finally:
                self.token = None

    def ping(self) -> dict:
        return self._call("ping", auth=False)

    # ------------------------------------------------- Repository
    def select(self, table, where=None, order=None, limit=None, offset=0):
        data = self._call("select", {"table": table, "where": where, "order": order,
                                     "limit": limit, "offset": offset})
        return [O.row_from_db(table, r) for r in data["rows"]]

    def count(self, table, where=None):
        return int(self._call("count", {"table": table, "where": where})["count"])

    def batch(self, ops_or_batch):
        ops = ops_or_batch.ops if isinstance(ops_or_batch, O.Batch) else list(ops_or_batch)
        # حوّل القيم إلى صيغة التخزين نفسها التي تتوقعها قاعدة الخادم
        wire = []
        for op in ops:
            op = dict(op)
            if "data" in op and op["data"] is not None and op.get("table") in O.schema.TABLES:
                op["data"] = {k: (v if (isinstance(v, str) and v.startswith(O.REF))
                                  else O.to_db(op["table"], k, v)) if k in O.schema.TABLES[op["table"]].col_map else v
                              for k, v in op["data"].items()}
            wire.append(op)
        return self._call("batch", {"ops": wire})["results"]

    def changes_since(self, seq, limit=500):
        rows = self._call("changes", {"since": seq, "limit": limit})["rows"]
        return [O.row_from_db("change_log", r) for r in rows]

    def put_file(self, filename, data):
        res = self._call("upload", {"filename": filename, "data": base64.b64encode(data).decode()})
        if res["sha256"] != hashlib.sha256(data).hexdigest():
            raise ValidationError("بصمة الملف المرفوع لا تطابق")
        return res["path"], res["sha256"]

    def get_file(self, path):
        return base64.b64decode(self._call("download", {"path": path})["data"])

    def init_schema(self):
        """الهيكل يُنشأ بمثبّت الخادم (install.php). هنا نتحقق فقط من إمكانية الوصول."""
        self.ping()
