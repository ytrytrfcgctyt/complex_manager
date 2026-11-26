"""عمليات الكتابة الذرية (Batch) المشتركة بين الأنماط الثلاثة.

بدل أن تكتب الخدمات SQL مباشرة، تبني قائمة عمليات. في SQLite وSQL Server تُنفَّذ
داخل معاملة واحدة، وفي النمط المستضاف تُرسَل دفعة واحدة إلى api.php فينفذها
داخل معاملة MySQL. العمليات تستطيع الإشارة إلى نتائج سابقة بـ "$ref:N".
"""
from __future__ import annotations

import json
from decimal import Decimal

from . import schema

REF = "$ref:"


class Batch:
    def __init__(self):
        self.ops: list[dict] = []

    def _add(self, op: dict) -> str:
        self.ops.append(op)
        return f"{REF}{len(self.ops) - 1}"

    def insert(self, table: str, data: dict) -> str:
        return self._add({"op": "insert", "table": table, "data": data})

    def update(self, table: str, id, data: dict, expected_version: int | None = None) -> str:
        return self._add({"op": "update", "table": table, "id": id, "data": data,
                          "expected_version": expected_version})

    def delete(self, table: str, id) -> str:
        return self._add({"op": "delete", "table": table, "id": id})

    def next_number(self, seq: str, prefix: str = "", width: int = 4) -> str:
        return self._add({"op": "next_number", "seq": seq, "prefix": prefix, "width": width})

    def __len__(self):
        return len(self.ops)


def resolve(value, results: list):
    """يستبدل "$ref:N" بنتيجة العملية N."""
    if isinstance(value, str) and value.startswith(REF):
        return results[int(value[len(REF):])]
    if isinstance(value, dict):
        return {k: resolve(v, results) for k, v in value.items()}
    return value


def to_db(table: str, col: str, value):
    """تحويل قيمة بايثون إلى قيمة تُخزَّن."""
    if value is None:
        return None
    t = schema.TABLES[table].type_of(col)
    if t in ("money", "rate"):
        return str(Decimal(str(value)))
    if t == "bool":
        return 1 if value else 0
    if t in ("int",):
        return int(value)
    if t == "real":
        return float(value)
    return value if isinstance(value, str) else str(value)


def from_db(table: str, col: str, value):
    """تحويل قيمة مخزّنة إلى نوع بايثون."""
    if value is None:
        return None
    t = schema.TABLES[table].type_of(col)
    if t in ("money", "rate"):
        return Decimal(str(value))
    if t == "bool":
        return bool(int(value))
    if t == "int":
        return int(value)
    if t == "real":
        return float(value)
    if t in ("date", "dt"):
        return str(value).replace("T", " ") if t == "dt" else str(value)[:10]
    return value


def row_from_db(table: str, row: dict) -> dict:
    return {k: from_db(table, k, v) for k, v in row.items()}


class _Enc(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return str(o)
        return super().default(o)


def dumps(obj) -> str:
    return json.dumps(obj, cls=_Enc, ensure_ascii=False, separators=(",", ":"))
