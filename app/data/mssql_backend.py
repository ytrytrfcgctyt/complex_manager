"""النمط الشبكي: SQL Server عبر pyodbc (ويندوز وماك فقط).

لم يُختبر هذا الملف مقابل سيرفر حقيقي في بيئة التطوير (لا يوجد SQL Server ولا pyodbc).
المنطق المشترك مُختبر عبر SQLite، وهنا الفروقات فقط: الترقيم، المعرّف التلقائي، الاتصال.
"""
from __future__ import annotations

import os
from contextlib import contextmanager

from .errors import AppError
from .sql_common import SqlRepository


class MssqlRepository(SqlRepository):
    dialect = "mssql"
    mode = "network"
    supports_branches = True
    supports_users = True

    def __init__(self, server: str, database: str, user: str, password: str,
                 driver: str = "ODBC Driver 18 for SQL Server", encrypt: bool = True,
                 trust_server_certificate: bool = False, files_dir: str | None = None):
        super().__init__(files_dir)
        try:
            import pyodbc  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise AppError("pyodbc غير مثبّت. النمط الشبكي يتطلب pyodbc ومشغّل ODBC.") from e
        self._pyodbc = pyodbc
        self._cs = (
            f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};UID={user};PWD={password};"
            f"Encrypt={'yes' if encrypt else 'no'};"
            f"TrustServerCertificate={'yes' if trust_server_certificate else 'no'};"
        )
        self._conn = pyodbc.connect(self._cs, autocommit=False)

    def _connection(self):
        return self._conn

    @contextmanager
    def _tx(self):
        cur = self._conn.cursor()
        try:
            yield cur
        except BaseException:
            self._conn.rollback()
            raise
        else:
            self._conn.commit()

    def _insert_returning_id(self, cur, sql, params):
        cur.execute(sql, params)
        cur.execute("SELECT CAST(SCOPE_IDENTITY() AS INT)")
        return int(cur.fetchone()[0])

    def _paginate(self, sql, order_sql, limit, offset, params):
        sql += order_sql
        if limit is not None:
            sql += " OFFSET ? ROWS FETCH NEXT ? ROWS ONLY"
            params = params + [int(offset or 0), int(limit)]
        elif offset:
            sql += " OFFSET ? ROWS"
            params = params + [int(offset)]
        return sql, params

    def backup_to(self, dest_path: str):
        """BACKUP DATABASE يعمل على جهاز السيرفر نفسه، فالمسار يجب أن يكون مساراً على السيرفر."""
        conn = self._pyodbc.connect(self._cs, autocommit=True)
        try:
            db = conn.getinfo(self._pyodbc.SQL_DATABASE_NAME)
            safe = dest_path.replace("'", "''")
            conn.execute(f"BACKUP DATABASE [{db}] TO DISK = N'{safe}' WITH INIT, COMPRESSION")
        finally:
            conn.close()

    def close(self):
        try:
            self._conn.close()
        except Exception:
            pass
