"""منطق SQL المشترك بين SQLite وSQL Server."""
from __future__ import annotations

import hashlib
import threading
from contextlib import contextmanager
from datetime import datetime

from . import ops as O
from . import schema
from .base import Repository
from .errors import ConflictError, NotFound, ValidationError

_OPS = {"=": "=", "!=": "<>", "<": "<", "<=": "<=", ">": ">", ">=": ">="}


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class SqlRepository(Repository):
    dialect = "sqlite"
    ph = "?"

    def __init__(self, files_dir: str | None = None):
        self._lock = threading.RLock()
        self.files_dir = files_dir

    # ------------------------------------------------- نقاط التخصيص لكل قاعدة
    def _connection(self):
        raise NotImplementedError

    @contextmanager
    def _tx(self):
        raise NotImplementedError

    def _insert_returning_id(self, cur, sql: str, params: list) -> int:
        raise NotImplementedError

    def _paginate(self, sql: str, order_sql: str, limit, offset, params: list):
        raise NotImplementedError

    # ------------------------------------------------- مساعدات
    def q(self, ident: str) -> str:
        return schema.quote(self.dialect, ident)

    def _table(self, name: str) -> schema.Table:
        try:
            return schema.TABLES[name]
        except KeyError:
            raise ValidationError(f"جدول غير معروف: {name}") from None

    def _check_col(self, t: schema.Table, col: str):
        if not t.has(col) and col != "version":
            raise ValidationError(f"عمود غير معروف: {t.name}.{col}")

    @staticmethod
    def _fetch(cur) -> list[dict]:
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def _where(self, t: schema.Table, where):
        if not where:
            return "", []
        conds = list(where.items()) if isinstance(where, dict) else list(where)
        parts, params = [], []
        for item in conds:
            col, op, val = (item[0], "=", item[1]) if len(item) == 2 else item
            self._check_col(t, col)
            c = self.q(col)
            ty = t.type_of(col) if col != "version" else "int"
            if op in ("isnull", "notnull") or (val is None and op in ("=", "!=")):
                parts.append(f"{c} IS {'NOT ' if op in ('notnull', '!=') else ''}NULL")
            elif op in _OPS:
                parts.append(f"{c} {_OPS[op]} {self.ph}")
                params.append(self._val(t, col, ty, val))
            elif op == "like":
                parts.append(f"{c} LIKE {self.ph}")
                params.append(str(val))
            elif op == "in":
                vals = list(val)
                if not vals:
                    parts.append("1 = 0")
                else:
                    parts.append(f"{c} IN ({', '.join([self.ph] * len(vals))})")
                    params += [self._val(t, col, ty, v) for v in vals]
            else:
                raise ValidationError(f"عملية مقارنة غير مدعومة: {op}")
        return " WHERE " + " AND ".join(parts), params

    def _val(self, t, col, ty, v):
        if col == "id" or col == "version":
            return int(v)
        return O.to_db(t.name, col, v)

    def _order(self, t: schema.Table, order: str | None) -> str:
        if not order:
            return f" ORDER BY {self.q('id')}"
        bits = []
        for part in order.split(","):
            toks = part.split()
            col = toks[0]
            d = toks[1].lower() if len(toks) > 1 else "asc"
            self._check_col(t, col)
            if d not in ("asc", "desc"):
                raise ValidationError("اتجاه ترتيب غير صالح")
            bits.append(f"{self.q(col)} {d.upper()}")
        return " ORDER BY " + ", ".join(bits)

    # ------------------------------------------------- القراءة
    def select(self, table, where=None, order=None, limit=None, offset=0):
        t = self._table(table)
        cols = ", ".join(self.q(c) for c in ["id"] + t.col_names)
        wsql, params = self._where(t, where)
        sql = f"SELECT {cols} FROM {self.q(table)}{wsql}"
        order_sql = self._order(t, order)
        sql, params = self._paginate(sql, order_sql, limit, offset, params)
        with self._lock:
            cur = self._connection().cursor()
            cur.execute(sql, params)
            rows = self._fetch(cur)
        return [O.row_from_db(table, r) for r in rows]

    def count(self, table, where=None):
        t = self._table(table)
        wsql, params = self._where(t, where)
        with self._lock:
            cur = self._connection().cursor()
            cur.execute(f"SELECT COUNT(*) FROM {self.q(table)}{wsql}", params)
            return int(cur.fetchone()[0])

    # ------------------------------------------------- الكتابة
    def batch(self, ops_or_batch):
        ops = ops_or_batch.ops if isinstance(ops_or_batch, O.Batch) else list(ops_or_batch)
        results: list = []
        with self._lock, self._tx() as cur:
            for op in ops:
                results.append(self._run(cur, O.resolve(op, results)))
        return results

    def _run(self, cur, op: dict):
        kind = op["op"]
        if kind == "insert":
            return self._insert(cur, op["table"], op["data"])
        if kind == "update":
            return self._update(cur, op["table"], op["id"], op["data"], op.get("expected_version"))
        if kind == "delete":
            return self._delete(cur, op["table"], op["id"])
        if kind == "next_number":
            return self._next_number(cur, op["seq"], op.get("prefix", ""), int(op.get("width", 4)))
        raise ValidationError(f"عملية غير معروفة: {kind}")

    def _clean(self, t: schema.Table, data: dict, insert: bool) -> dict:
        out = {}
        for k, v in data.items():
            if k in ("id", "version"):
                continue
            if k not in t.col_map:
                raise ValidationError(f"عمود غير معروف: {t.name}.{k}")
            out[k] = O.to_db(t.name, k, v)
        if insert:
            for c in t.cols:
                if c.name == "version":
                    out["version"] = 1
                elif c.name not in out and c.default is not None:
                    out[c.name] = O.to_db(t.name, c.name, c.default)
        return out

    def _get_row(self, cur, t: schema.Table, id):
        cols = ", ".join(self.q(c) for c in ["id"] + t.col_names)
        cur.execute(f"SELECT {cols} FROM {self.q(t.name)} WHERE {self.q('id')} = {self.ph}", [int(id)])
        rows = self._fetch(cur)
        return rows[0] if rows else None

    def _insert(self, cur, table, data):
        t = self._table(table)
        row = self._clean(t, data, True)
        cols = list(row)
        sql = (f"INSERT INTO {self.q(table)} ({', '.join(self.q(c) for c in cols)}) "
               f"VALUES ({', '.join([self.ph] * len(cols))})")
        new_id = self._insert_returning_id(cur, sql, [row[c] for c in cols])
        self._log(cur, t, new_id, "insert", None, {"id": new_id, **row})
        return new_id

    def _update(self, cur, table, id, data, expected_version):
        t = self._table(table)
        before = self._get_row(cur, t, id)
        if before is None:
            raise NotFound(f"{table}#{id}")
        if t.tracked and expected_version is not None and int(before["version"]) != int(expected_version):
            raise ConflictError(f"{table}#{id}", current=before["version"])
        row = self._clean(t, data, False)
        if not row:
            return int(before.get("version") or 0)
        sets = [f"{self.q(c)} = {self.ph}" for c in row]
        params = list(row.values())
        if t.tracked:
            sets.append(f"{self.q('version')} = {self.q('version')} + 1")
        sql = f"UPDATE {self.q(table)} SET {', '.join(sets)} WHERE {self.q('id')} = {self.ph}"
        params.append(int(id))
        if t.tracked:
            sql += f" AND {self.q('version')} = {self.ph}"
            params.append(int(before["version"]))
        cur.execute(sql, params)
        if t.tracked and cur.rowcount == 0:
            raise ConflictError(f"{table}#{id}")
        after = self._get_row(cur, t, id)
        self._log(cur, t, int(id), "update", before, after)
        return int(after.get("version") or 0) if t.tracked else 0

    def _delete(self, cur, table, id):
        t = self._table(table)
        before = self._get_row(cur, t, id)
        if before is None:
            raise NotFound(f"{table}#{id}")
        cur.execute(f"DELETE FROM {self.q(table)} WHERE {self.q('id')} = {self.ph}", [int(id)])
        self._log(cur, t, int(id), "delete", before, None)
        return True

    def _next_number(self, cur, seq, prefix, width):
        up = f"UPDATE {self.q('sequences')} SET {self.q('value')} = {self.q('value')} + 1 WHERE {self.q('name')} = {self.ph}"
        cur.execute(up, [seq])
        if cur.rowcount == 0:
            cur.execute(f"INSERT INTO {self.q('sequences')} ({self.q('name')}, {self.q('value')}) "
                        f"VALUES ({self.ph}, 1)", [seq])
        cur.execute(f"SELECT {self.q('value')} FROM {self.q('sequences')} WHERE {self.q('name')} = {self.ph}", [seq])
        n = int(cur.fetchone()[0])
        return f"{prefix}{n:0{width}d}"

    def _log(self, cur, t: schema.Table, rid: int, op: str, before, after):
        if not t.tracked:
            return
        ts = now_str()
        cur.execute(
            f"INSERT INTO {self.q('change_log')} ({', '.join(self.q(c) for c in ('ts', 'table_name', 'record_id', 'op', 'user_id', 'branch_id'))}) "
            f"VALUES ({', '.join([self.ph] * 6)})",
            [ts, t.name, rid, op, self.user_id, self.branch_id])
        cur.execute(
            f"INSERT INTO {self.q('audit_log')} ({', '.join(self.q(c) for c in ('ts', 'user_id', 'action', 'table_name', 'record_id', 'before_json', 'after_json'))}) "
            f"VALUES ({', '.join([self.ph] * 7)})",
            [ts, self.user_id, op, t.name, rid,
             O.dumps(before) if before is not None else None,
             O.dumps(after) if after is not None else None])

    # ------------------------------------------------- المزامنة والملفات
    def changes_since(self, seq, limit=500):
        t = self._table("change_log")
        return self.select("change_log", [("id", ">", seq)], order="id", limit=limit)

    def put_file(self, filename, data):
        import os
        if not self.files_dir:
            raise ValidationError("مجلد المرفقات غير محدد")
        os.makedirs(self.files_dir, exist_ok=True)
        digest = hashlib.sha256(data).hexdigest()
        safe = "".join(ch for ch in os.path.basename(filename) if ch.isalnum() or ch in "._-") or "file"
        path = f"{digest[:2]}/{digest[:16]}_{safe}"
        full = os.path.join(self.files_dir, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        return path, digest

    def get_file(self, path):
        import os
        full = os.path.normpath(os.path.join(self.files_dir, path))
        if not full.startswith(os.path.normpath(self.files_dir)):
            raise ValidationError("مسار غير صالح")
        with open(full, "rb") as f:
            return f.read()

    # ------------------------------------------------- الهيكل
    def init_schema(self):
        with self._lock:
            conn = self._connection()
            cur = conn.cursor()
            for stmt in schema.create_statements(self.dialect):
                cur.execute(stmt)
            conn.commit()
        if not self._get_setting("schema_version"):
            self.insert("settings", {"k": "schema_version", "v": str(schema.SCHEMA_VERSION)})
        self._migrate_schema()

    def _get_setting(self, key):
        rows = self.select("settings", {"k": key}, limit=1)
        return rows[0]["v"] if rows else None

    def _migrate_schema(self):
        current = int(self._get_setting("schema_version") or 1)
        additions = {"units": {"quantity": ("int", 1)},
                     "contracts": {"unit_count": ("int", 1), "unit_numbers": ("text", "[]")},
                     "bookings": {"unit_count": ("int", 1)}, "maintenance": {"unit_count": ("int", 0)}}
        with self._lock:
            conn = self._connection()
            cur = conn.cursor()
            for table, columns in additions.items():
                for column, (col_type, default) in columns.items():
                    sql_type = schema._TYPES[self.dialect][col_type]
                    default_sql = str(int(default)) if col_type == "int" else "'" + str(default).replace("'", "''") + "'"
                    if self.dialect == "sqlite":
                        cur.execute(f"PRAGMA table_info({self.q(table)})")
                        exists = any(row[1] == column for row in cur.fetchall())
                    elif self.dialect == "mssql":
                        cur.execute(f"SELECT COL_LENGTH(N'{table}', N'{column}')")
                        exists = cur.fetchone()[0] is not None
                    else:
                        cur.execute("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
                                    f"WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = '{table}' AND COLUMN_NAME = '{column}'")
                        exists = cur.fetchone()[0] > 0
                    if not exists:
                        cur.execute(f"ALTER TABLE {self.q(table)} ADD {self.q(column)} {sql_type} NULL")
                    cur.execute(f"UPDATE {self.q(table)} SET {self.q(column)} = {default_sql} "
                                f"WHERE {self.q(column)} IS NULL")
            conn.commit()
        if current != schema.SCHEMA_VERSION:
            rows = self.select("settings", {"k": "schema_version"}, limit=1)
            if rows:
                self.update("settings", rows[0]["id"], {"v": str(schema.SCHEMA_VERSION)})
