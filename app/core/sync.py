"""المزامنة اللحظية بين الأجهزة: Polling ذكي عبر جدول change_log.

كل جهاز يحتفظ بآخر رقم تغيير وصله ويسأل: «أعطني ما بعد X». الفاصل يتكيف:
سريع (3 ثوانٍ) والتطبيق مفتوح، ويبطؤ في الخلفية.
"""
from __future__ import annotations

import threading
from typing import Callable

from ..data.base import Repository
from ..data.errors import OfflineError

FAST, SLOW = 3.0, 30.0


def describe(change: dict) -> tuple[str, dict]:
    """نص إشعار عام (مفتاح ترجمة + معاملات) دون مبالغ أو أسماء حساسة."""
    t, op = change["table_name"], change["op"]
    key = {
        ("vouchers", "insert"): "notify.voucher_added",
        ("contracts", "insert"): "notify.contract_added",
        ("contracts", "update"): "notify.contract_updated",
        ("bookings", "insert"): "notify.booking_added",
        ("maintenance", "insert"): "notify.maintenance_added",
        ("tenants", "insert"): "notify.tenant_added",
    }.get((t, op), "notify.generic")
    return key, {"table": t, "op": op, "id": change["record_id"], "user_id": change["user_id"]}


class ChangePoller:
    def __init__(self, repo: Repository, on_changes: Callable[[list[dict]], None],
                 on_offline: Callable[[], None] | None = None, start_seq: int | None = None,
                 my_user_id: int | None = None):
        self.repo = repo
        self.on_changes = on_changes
        self.on_offline = on_offline
        self.my_user_id = my_user_id
        self.last_seq = start_seq if start_seq is not None else self._head()
        self.interval = FAST
        self.foreground = True
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _head(self) -> int:
        rows = self.repo.select("change_log", order="id desc", limit=1)
        return rows[0]["id"] if rows else 0

    def poll_once(self) -> list[dict]:
        rows = self.repo.changes_since(self.last_seq)
        if rows:
            self.last_seq = rows[-1]["id"]
            # لا نُنبّه المستخدم بتغييراته هو
            others = [r for r in rows if r["user_id"] != self.my_user_id]
            if others:
                self.on_changes(others)
        return rows

    def set_foreground(self, fg: bool):
        self.foreground = fg
        self.interval = FAST if fg else SLOW

    def start(self):
        if self._thread:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True, name="change-poller")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.wait(self.interval):
            try:
                self.poll_once()
            except OfflineError:
                if self.on_offline:
                    self.on_offline()
            except Exception:
                pass
