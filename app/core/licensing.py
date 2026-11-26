"""الترخيص: تجربة 30 يوماً بكل الميزات، ثم تفعيل دائم (محلي/شبكي) أو اشتراك شهري (مستضاف).

التحقق من الخادم المركزي، لا من ساعة الجهاز. الخادم يوقّع الرد بـ Ed25519 والتطبيق يحمل
المفتاح العام فقط، فيعمل التحقق دون إنترنت ضمن مهلة سماح، ولا يمكن تزوير الرد.
الرجوع بساعة الجهاز للخلف يُكتشف بتسجيل أكبر وقت شوهد.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

TRIAL_DAYS = 30
OFFLINE_GRACE_DAYS = 7        # كم يوماً يُسمح بالعمل دون الاتصال بخادم الترخيص (المحلي/الشبكي)


@dataclass
class LicenseState:
    status: str               # trial | active | subscription | expired | subscription_expired | invalid | unknown
    days_left: int | None = None
    kind: str | None = None
    message: str = ""

    @property
    def usable(self) -> bool:
        return self.status in ("trial", "active", "subscription")


def verify_signed(payload_b64: str, signature_b64: str, public_key_b64: str) -> dict:
    pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
    try:
        pub.verify(base64.b64decode(signature_b64), payload_b64.encode())
    except InvalidSignature as e:
        raise ValueError("توقيع الترخيص غير صالح") from e
    return json.loads(base64.b64decode(payload_b64))


def evaluate(payload: dict, now: float, last_seen: float, mode: str) -> LicenseState:
    """يقيّم حالة الترخيص من رد الخادم الموقّع."""
    effective_now = max(now, last_seen)            # ساعة تُعاد للخلف لا تعيد الأيام
    issued = float(payload.get("issued_at", 0))
    kind = payload.get("kind")
    if now + 300 < last_seen:
        return LicenseState("invalid", kind=kind, message="ساعة الجهاز رُجعت للخلف. اتصل بالإنترنت للتحقق.")
    if kind == "trial":
        ends = float(payload["trial_ends"])
        left = int((ends - effective_now) // 86400)
        if effective_now >= ends:
            return LicenseState("expired", 0, kind, "انتهت الفترة التجريبية")
        return LicenseState("trial", left + 1, kind)
    if kind == "perpetual":
        if (effective_now - issued) > OFFLINE_GRACE_DAYS * 86400 and mode != "local":
            return LicenseState("unknown", None, kind, "يلزم الاتصال بخادم الترخيص للتحقق")
        return LicenseState("active", None, kind)
    if kind == "subscription":
        until = float(payload["valid_until"])
        if effective_now >= until:
            return LicenseState("subscription_expired", 0, kind, "انتهى الاشتراك")
        return LicenseState("subscription", int((until - effective_now) // 86400) + 1, kind)
    return LicenseState("invalid", message="نوع ترخيص غير معروف")


class LicenseClient:
    def __init__(self, server_url: str, public_key_b64: str, store_path: str, mode: str = "local",
                 timeout: float = 10, allow_http: bool = False):
        if not server_url.startswith("https://") and not (allow_http and server_url.startswith("http://")):
            raise ValueError("خادم الترخيص يتطلب HTTPS")
        self.url = server_url
        self.pub = public_key_b64
        self.path = store_path
        self.mode = mode
        self.timeout = timeout
        self._store = self._load()
        if "device_id" not in self._store:
            self._store["device_id"] = uuid.uuid4().hex
            self._save()

    @property
    def device_id(self) -> str:
        return self._store["device_id"]

    def _load(self) -> dict:
        try:
            return json.load(open(self.path, encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        tmp = self.path + ".tmp"
        json.dump(self._store, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, self.path)

    def _post(self, action: str, extra: dict | None = None) -> dict:
        body = json.dumps({"action": action, "device_id": self.device_id, "mode": self.mode,
                           **(extra or {})}).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read().decode())

    def refresh(self, license_key: str | None = None) -> LicenseState:
        """يسأل الخادم (يبدأ التجربة تلقائياً أول مرة). عند الفشل يُستعمل الرد المخزَّن."""
        try:
            data = self._post("check", {"license_key": license_key or self._store.get("license_key")})
            if not data.get("ok"):
                return LicenseState("invalid", message=data.get("error", {}).get("message", ""))
            payload = verify_signed(data["payload"], data["signature"], self.pub)
            if payload.get("device_id") != self.device_id:
                return LicenseState("invalid", message="الترخيص لجهاز آخر")
            self._store.update(payload_b64=data["payload"], signature=data["signature"],
                               last_seen=max(float(self._store.get("last_seen", 0)), float(payload["issued_at"])))
            if license_key:
                self._store["license_key"] = license_key
            self._save()
        except ValueError:
            return LicenseState("invalid", message="رد الخادم غير موقّع بمفتاحنا")
        except (urllib.error.URLError, OSError, TimeoutError):
            pass
        return self.state()

    def activate(self, license_key: str) -> LicenseState:
        return self.refresh(license_key)

    def state(self) -> LicenseState:
        if "payload_b64" not in self._store:
            return LicenseState("unknown", message="لم يتم التحقق من الترخيص بعد")
        try:
            payload = verify_signed(self._store["payload_b64"], self._store["signature"], self.pub)
        except ValueError:
            return LicenseState("invalid", message="بيانات الترخيص تالفة")
        now = time.time()
        st = evaluate(payload, now, float(self._store.get("last_seen", 0)), self.mode)
        if now > float(self._store.get("last_seen", 0)):
            self._store["last_seen"] = now
            self._save()
        return st


def fmt_date(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
