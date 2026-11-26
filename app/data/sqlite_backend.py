"""النمط المحلي: قاعدة SQLite بمسار منفصل عن التطبيق، مع تشفير SQLCipher إن توفّر."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager

from .errors import AppError
from .sql_common import SqlRepository


def _sqlcipher():
    for name in ("sqlcipher3.dbapi2", "pysqlcipher3.dbapi2"):
        try:
            mod = __import__(name, fromlist=["connect"])
            return mod
        except ImportError:
            continue
    return None


class SqliteRepository(SqlRepository):
    dialect = "sqlite"
    mode = "local"
    supports_branches = False
    supports_users = False

    def __init__(self, path: str, key: str | None = None, require_encryption: bool = False,
                 files_dir: str | None = None):
        super().__init__(files_dir or os.path.join(os.path.dirname(os.path.abspath(path)), "attachments"))
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.encrypted = False
        mod = _sqlcipher() if key else None
        if key and mod is None and require_encryption:
            raise AppError("SQLCipher غير متوفر والتشفير إلزامي")
        driver = mod or sqlite3
        self._conn = driver.connect(path, check_same_thread=False, isolation_level=None)
        if key and mod is not None:
            self._conn.execute("PRAGMA key = '{}'".format(key.replace("'", "")))
            self.encrypted = True
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA synchronous = NORMAL")

    def _connection(self):
        return self._conn

    @contextmanager
    def _tx(self):
        cur = self._conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            yield cur
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")

    def _insert_returning_id(self, cur, sql, params):
        cur.execute(sql, params)
        return int(cur.lastrowid)

    def _paginate(self, sql, order_sql, limit, offset, params):
        sql += order_sql
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params = params + [int(limit), int(offset or 0)]
        elif offset:
            sql += " LIMIT -1 OFFSET ?"
            params = params + [int(offset)]
        return sql, params

    def init_schema(self):
        # في sqlite يجب تنفيذ DDL خارج BEGIN؛ وضع autocommit مفعّل
        from . import schema
        cur = self._conn.cursor()
        for stmt in schema.create_statements("sqlite"):
            cur.execute(stmt)
        if self._get_setting("schema_version") is None:
            self.insert("settings", {"k": "schema_version", "v": str(schema.SCHEMA_VERSION)})
        self._migrate_schema()

    def backup_to(self, dest_path: str):
        """نسخة متسقة أثناء العمل (واجهة النسخ الاحتياطي الرسمية في SQLite)."""
        os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
        dst = sqlite3.connect(dest_path)
        try:
            with self._lock:
                self._conn.backup(dst)
        finally:
            dst.close()

    def close(self):
        try:
            self._conn.close()
        except Exception:
            pass
