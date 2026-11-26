"""المصدر الوحيد لهيكل قاعدة البيانات (SQLite / SQL Server / MySQL).

كل الأنماط الثلاثة تُبنى من هذا الملف، ويُولَّد منه أيضاً ملف الخادم
(server/hosted/schema.json و schema.sql) عبر tools/gen_server_schema.py.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

SCHEMA_VERSION = 4

# أنواع الأعمدة: str, text, int, money, rate, real, date, dt, bool


@dataclass(frozen=True)
class Col:
    name: str
    type: str = "str"
    fk: str | None = None
    default: object = None


class Table:
    def __init__(self, name, cols, tracked=True, unique=(), indexes=()):
        self.name = name
        self.cols = list(cols)
        self.tracked = tracked
        self.unique = [tuple(u) for u in unique]
        self.indexes = [tuple(i) for i in indexes]
        self.col_map = {c.name: c for c in self.cols}

    @property
    def col_names(self):
        return [c.name for c in self.cols]

    def has(self, col: str) -> bool:
        return col == "id" or col in self.col_map

    def type_of(self, col: str) -> str:
        return "int" if col == "id" else self.col_map[col].type


TABLES: "OrderedDict[str, Table]" = OrderedDict()


def C(name, type="str", fk=None, default=None):
    return Col(name, type, fk, default)


def T(name, *cols, tracked=True, unique=(), indexes=()):
    cols = list(cols)
    if tracked:
        cols.append(C("version", "int", default=1))
    TABLES[name] = Table(name, cols, tracked, unique, indexes)


# ---------------------------------------------------------------- الإعدادات
T("settings", C("k"), C("v", "text"), unique=[("k",)])
T("branches", C("name"), C("note", "text"))
T("users", C("username"), C("password_hash"), C("full_name"), C("role", default="employee"),
  C("branch_id", "int", "branches"), C("active", "bool", default=True),
  C("failed_attempts", "int", default=0), C("locked_until", "dt"), C("language"),
  unique=[("username",)])
T("currencies", C("code"), C("name"), C("symbol"), C("rate", "rate", default=1),
  C("decimals", "int", default=0), C("is_main", "bool", default=False),
  C("is_preferred", "bool", default=False), C("active", "bool", default=True),
  unique=[("code",)])
T("taxes", C("name"), C("pct", "rate", default=0), C("active", "bool", default=True))

# ---------------------------------------------------------------- العقارات
T("owners", C("name"), C("share_pct", "rate", default=100), C("phone"),
  C("active", "bool", default=True))
T("complexes", C("name"), C("address", "text"), C("owner_id", "int", "owners"))
T("buildings", C("complex_id", "int", "complexes"), C("name"), indexes=[("complex_id",)])
T("unit_types", C("name"))
T("floors", C("name"))
T("unit_groups", C("name"), C("price_month", "money"), C("price_day", "money"),
  C("price_night", "money"), C("price_hour", "money"), C("currency_id", "int", "currencies"))
T("units", C("building_id", "int", "buildings"), C("code"), C("type_id", "int", "unit_types"),
  C("floor_id", "int", "floors"), C("group_id", "int", "unit_groups"),
  C("quantity", "int", default=1), C("rent_kind", default="month"), C("price", "money"), C("currency_id", "int", "currencies"),
  C("status", default="vacant"), C("note", "text"),
  unique=[("building_id", "code")], indexes=[("status",), ("group_id",)])
T("prop_defs", C("name"), C("kind", default="bool"), C("diff_type", default="none"),
  C("diff_value", "money"), C("applies_to"))
T("unit_props", C("unit_id", "int", "units"), C("prop_id", "int", "prop_defs"), C("value"),
  indexes=[("unit_id",)])

# ---------------------------------------------------------------- الناس والعقود
T("tenants", C("name"), C("phone"), C("national_id"), C("guarantor"), C("guarantor_phone"),
  C("address", "text"), C("branch_id", "int", "branches"), C("collector_id", "int", "users"),
  C("note", "text"), indexes=[("name",), ("phone",)])
T("attachments", C("owner_type"), C("owner_id", "int"), C("filename"), C("sha256"),
  C("path"), C("size", "int"), indexes=[("owner_type", "owner_id")])
T("contracts", C("no"), C("unit_id", "int", "units"), C("tenant_id", "int", "tenants"),
  C("unit_numbers", "text", default="[]"), C("start_date", "date"), C("end_date", "date"), C("rent_kind", default="month"),
  C("qty", "int", default=1), C("unit_count", "int", default=1), C("price", "money"), C("currency_id", "int", "currencies"),
  C("tax_pct", "rate", default=0), C("service_fee", "money"), C("service_kind", default="monthly"),
  C("deposit", "money"), C("grace_days", "int", default=0),
  C("late_fee_enabled", "bool", default=False), C("late_fee_type", default="fixed"),
  C("late_fee_value", "money"), C("status", default="draft"),
  C("renewed_from", "int", "contracts"), C("collector_id", "int", "users"),
  C("branch_id", "int", "branches"), C("note", "text"),
  unique=[("no",)], indexes=[("unit_id",), ("tenant_id",), ("status",), ("end_date",)])
T("contract_amendments", C("contract_id", "int", "contracts"), C("effective_date", "date"),
  C("new_price", "money"), C("note", "text"), indexes=[("contract_id",)])
T("installments", C("contract_id", "int", "contracts"), C("seq", "int"), C("due_date", "date"),
  C("rent", "money"), C("tax", "money"), C("service", "money"), C("paid", "money"),
  C("late_fee", "money"), C("late_fee_waived", "bool", default=False),
  C("waived_by", "int", "users"), C("waive_reason"), C("status", default="due"),
  indexes=[("contract_id",), ("due_date",), ("status",)])
T("bookings", C("unit_id", "int", "units"), C("tenant_id", "int", "tenants"), C("unit_count", "int", default=1),
  C("start_dt", "dt"), C("end_dt", "dt"), C("status", default="tentative"),
  C("deposit", "money"), C("contract_id", "int", "contracts"),
  C("branch_id", "int", "branches"), C("note", "text"),
  indexes=[("unit_id", "start_dt")])

# ---------------------------------------------------------------- المالية
T("expense_categories", C("name"), C("kind", default="expense"))
T("employees", C("name"), C("job"), C("pay_kind", default="monthly_fixed"),
  C("base_amount", "money"), C("currency_id", "int", "currencies"),
  C("active", "bool", default=True))
T("vouchers", C("no"), C("kind"), C("vdate", "date"), C("currency_id", "int", "currencies"),
  C("amount", "money"), C("rate", "rate", default=1), C("contract_id", "int", "contracts"),
  C("installment_id", "int", "installments"), C("tenant_id", "int", "tenants"),
  C("category_id", "int", "expense_categories"), C("owner_id", "int", "owners"),
  C("employee_id", "int", "employees"), C("description", "text"),
  C("user_id", "int", "users"), C("branch_id", "int", "branches"),
  C("status", default="approved"), C("cancel_reason"), C("approved_by", "int", "users"),
  C("created_at", "dt"),
  unique=[("no",)], indexes=[("vdate",), ("kind",), ("status",), ("contract_id",)])
T("payroll_lines", C("pay_month"), C("employee_id", "int", "employees"), C("base", "money"),
  C("qty", "real", default=1), C("bonus", "money"), C("deduction", "money"),
  C("net", "money"), C("status", default="draft"), C("voucher_id", "int", "vouchers"),
  indexes=[("pay_month",)])
T("owner_draws", C("owner_id", "int", "owners"), C("ddate", "date"),
  C("currency_id", "int", "currencies"), C("amount", "money"),
  C("voucher_id", "int", "vouchers"))
T("maintenance", C("unit_id", "int", "units"), C("unit_count", "int", default=0), C("title"), C("priority", default="normal"),
  C("status", default="new"), C("tech_name"), C("cost", "money"),
  C("currency_id", "int", "currencies"), C("opened", "dt"), C("closed", "dt"),
  C("voucher_id", "int", "vouchers"), C("charge_tenant", "bool", default=False),
  C("branch_id", "int", "branches"), indexes=[("status",)])
T("periods", C("pyear", "int"), C("pmonth", "int"), C("status", default="open"),
  C("locked_at", "dt"), C("rates", "text"), unique=[("pyear", "pmonth")])
T("cash_counts", C("cdate", "date"), C("currency_id", "int", "currencies"),
  C("book_balance", "money"), C("actual", "money"), C("diff", "money"),
  C("user_id", "int", "users"))

# ---------------------------------------------------------------- جداول النظام (بلا تتبع)
T("sequences", C("name"), C("value", "int", default=0), tracked=False, unique=[("name",)])
T("audit_log", C("ts", "dt"), C("user_id", "int"), C("action"), C("table_name"),
  C("record_id", "int"), C("before_json", "text"), C("after_json", "text"),
  tracked=False, indexes=[("table_name", "record_id")])
T("change_log", C("ts", "dt"), C("table_name"), C("record_id", "int"), C("op"),
  C("user_id", "int"), C("branch_id", "int"), tracked=False)

SYSTEM_TABLES = ("sequences", "audit_log", "change_log")

# ---------------------------------------------------------------- مولّد DDL
_TYPES = {
    "sqlite": {"str": "TEXT", "text": "TEXT", "int": "INTEGER", "money": "TEXT", "rate": "TEXT",
               "real": "REAL", "date": "TEXT", "dt": "TEXT", "bool": "INTEGER"},
    "mssql": {"str": "NVARCHAR(190)", "text": "NVARCHAR(MAX)", "int": "INT",
              "money": "DECIMAL(18,4)", "rate": "DECIMAL(18,6)", "real": "FLOAT",
              "date": "DATE", "dt": "DATETIME2", "bool": "BIT"},
    "mysql": {"str": "VARCHAR(190)", "text": "TEXT", "int": "INT", "money": "DECIMAL(18,4)",
              "rate": "DECIMAL(18,6)", "real": "DOUBLE", "date": "DATE", "dt": "DATETIME",
              "bool": "TINYINT(1)"},
}
_PK = {"sqlite": "INTEGER PRIMARY KEY AUTOINCREMENT", "mssql": "INT IDENTITY(1,1) PRIMARY KEY",
       "mysql": "INT AUTO_INCREMENT PRIMARY KEY"}


def quote(dialect: str, ident: str) -> str:
    if dialect == "mssql":
        return f"[{ident}]"
    if dialect == "mysql":
        return f"`{ident}`"
    return f'"{ident}"'


def _ix_name(t: Table, cols, unique=False):
    return ("ux_" if unique else "ix_") + t.name + "_" + "_".join(cols)


def create_statements(dialect: str) -> list[str]:
    q = lambda s: quote(dialect, s)  # noqa: E731
    out: list[str] = []
    for t in TABLES.values():
        lines = [f"{q('id')} {_PK[dialect]}"]
        for c in t.cols:
            lines.append(f"{q(c.name)} {_TYPES[dialect][c.type]} NULL")
        if dialect == "mysql":
            for u in t.unique:
                lines.append(f"UNIQUE KEY {_ix_name(t, u, True)} ({', '.join(q(x) for x in u)})")
            for i in t.indexes:
                lines.append(f"KEY {_ix_name(t, i)} ({', '.join(q(x) for x in i)})")
        body = ",\n  ".join(lines)
        if dialect == "sqlite":
            out.append(f"CREATE TABLE IF NOT EXISTS {q(t.name)} (\n  {body}\n)")
        elif dialect == "mssql":
            out.append(f"IF OBJECT_ID(N'{t.name}', N'U') IS NULL CREATE TABLE {q(t.name)} (\n  {body}\n)")
        else:
            out.append(f"CREATE TABLE IF NOT EXISTS {q(t.name)} (\n  {body}\n) "
                       "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")
        if dialect != "mysql":
            for u in t.unique:
                out.append(_index_sql(dialect, t, u, True))
            for i in t.indexes:
                out.append(_index_sql(dialect, t, i, False))
    return out


def _index_sql(dialect, t: Table, cols, unique):
    q = lambda s: quote(dialect, s)  # noqa: E731
    name = _ix_name(t, cols, unique)
    cl = ", ".join(q(c) for c in cols)
    u = "UNIQUE " if unique else ""
    if dialect == "sqlite":
        return f"CREATE {u}INDEX IF NOT EXISTS {name} ON {q(t.name)} ({cl})"
    return (f"IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = '{name}' "
            f"AND object_id = OBJECT_ID(N'{t.name}')) CREATE {u}INDEX {name} ON {q(t.name)} ({cl})")


def export_json() -> dict:
    """يُستعمل لتوليد ملف قائمة السماح لخادم PHP."""
    return {
        "version": SCHEMA_VERSION,
        "system_tables": list(SYSTEM_TABLES),
        "tables": {
            t.name: {
                "tracked": t.tracked,
                "cols": {c.name: c.type for c in t.cols},
                "unique": [list(u) for u in t.unique],
                "indexes": [list(i) for i in t.indexes],
            } for t in TABLES.values()
        },
    }
