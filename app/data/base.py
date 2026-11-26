"""الواجهة الموحدة لكل أنماط الاتصال. بقية التطبيق لا يعرف أي نمط يعمل تحته."""
from __future__ import annotations

from abc import ABC, abstractmethod

from .ops import Batch


class Repository(ABC):
    mode = "base"          # local | network | hosted
    supports_branches = False
    supports_users = False

    user_id: int | None = None
    branch_id: int | None = None

    def set_user(self, user_id, branch_id=None):
        self.user_id = user_id
        self.branch_id = branch_id

    # ----- القراءة
    @abstractmethod
    def select(self, table: str, where=None, order: str | None = None,
               limit: int | None = None, offset: int = 0) -> list[dict]: ...

    @abstractmethod
    def count(self, table: str, where=None) -> int: ...

    def get(self, table: str, id) -> dict | None:
        rows = self.select(table, {"id": id}, limit=1)
        return rows[0] if rows else None

    # ----- الكتابة (كلها عبر Batch لتكون ذرية)
    @abstractmethod
    def batch(self, ops_or_batch) -> list: ...

    def insert(self, table: str, data: dict) -> int:
        b = Batch()
        b.insert(table, data)
        return self.batch(b)[0]

    def update(self, table: str, id, data: dict, expected_version: int | None = None) -> int:
        b = Batch()
        b.update(table, id, data, expected_version)
        return self.batch(b)[0]

    def delete(self, table: str, id) -> None:
        b = Batch()
        b.delete(table, id)
        self.batch(b)

    def next_number(self, seq: str, prefix: str = "", width: int = 4) -> str:
        b = Batch()
        b.next_number(seq, prefix, width)
        return self.batch(b)[0]

    # ----- المزامنة والملفات
    @abstractmethod
    def changes_since(self, seq: int, limit: int = 500) -> list[dict]: ...

    @abstractmethod
    def put_file(self, filename: str, data: bytes) -> tuple[str, str]:
        """يحفظ الملف ويعيد (path, sha256)."""

    @abstractmethod
    def get_file(self, path: str) -> bytes: ...

    # ----- دورة الحياة
    @abstractmethod
    def init_schema(self) -> None: ...

    def close(self) -> None:  # pragma: no cover
        pass
