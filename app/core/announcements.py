"""إشعارات المطوّر المركزية (تحديثات قريبة، صيانة، تنبيهات...) من خادمك المركزي.

يعمل في كل الأنماط (حتى المحلي) لأنه لا يعتمد على استضافة الزبون. إن لم يتوفر إنترنت
لا يظهر شيء ولا يتعطل النظام. الإشعارات موقّعة بالمفتاح نفسه فلا تُزوَّر.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .licensing import verify_signed

LEVELS = ("info", "warning", "critical")


class AnnouncementClient:
    def __init__(self, server_url: str, public_key_b64: str, context: dict, timeout: float = 8,
                 allow_http: bool = False):
        if not server_url.startswith("https://") and not (allow_http and server_url.startswith("http://")):
            raise ValueError("الخادم يتطلب HTTPS")
        self.url, self.pub, self.ctx, self.timeout = server_url, public_key_b64, context, timeout
        self.read_ids: set[int] = set()

    def fetch(self) -> list[dict]:
        """context: device_id, mode, platform, version, lang, license_state."""
        body = json.dumps({"action": "announcements", **self.ctx}).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode())
        except (urllib.error.URLError, OSError, TimeoutError, ValueError):
            return []
        out = []
        for item in data.get("items", []):
            try:
                p = verify_signed(item["payload"], item["signature"], self.pub)
            except Exception:
                continue
            lang = self.ctx.get("lang", "ar")
            text = p.get("texts", {}).get(lang) or p.get("texts", {}).get("en") or next(iter(p.get("texts", {}).values()), {})
            out.append({"id": p["id"], "level": p.get("level", "info"), "title": text.get("title", ""),
                        "body": text.get("body", ""), "action": p.get("action"),
                        "starts": p.get("starts"), "ends": p.get("ends"), "read": p["id"] in self.read_ids})
        return out

    def mark_read(self, ann_id: int):
        self.read_ids.add(ann_id)
        body = json.dumps({"action": "ack", "id": ann_id, **{k: self.ctx.get(k) for k in ("device_id",)}}).encode()
        try:
            urllib.request.urlopen(urllib.request.Request(self.url, data=body,
                                   headers={"Content-Type": "application/json"}), timeout=self.timeout).read()
        except Exception:
            pass
