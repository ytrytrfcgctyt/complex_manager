"""الرواتب والأجور: شهري ثابت، شهري غير ثابت، يومي، بالساعة."""
from __future__ import annotations

from decimal import Decimal

from ..data.base import Repository
from ..data.errors import PermissionDenied, ValidationError
from ..data.ops import Batch
from . import security
from .money import D, quantize

PAY_KINDS = ("monthly_fixed", "monthly_variable", "daily", "hourly")


def compute_line(emp: dict, qty=1, variable_amount=None, bonus=0, deduction=0, decimals=0) -> dict:
    kind = emp["pay_kind"]
    if kind == "monthly_fixed":
        base, q = D(emp["base_amount"]), 1
    elif kind == "monthly_variable":
        if variable_amount is None:
            raise ValidationError("أدخل مبلغ هذا الشهر للأجر غير الثابت")
        base, q = D(variable_amount), 1
    elif kind in ("daily", "hourly"):
        q = D(qty)
        base = D(emp["base_amount"]) * q
    else:
        raise ValidationError("نوع أجر غير معروف")
    net = base + D(bonus) - D(deduction)
    if net < 0:
        raise ValidationError("الصافي سالب: الخصومات أكبر من المستحق")
    return {"base": quantize(base, decimals), "qty": float(q), "bonus": D(bonus),
            "deduction": D(deduction), "net": quantize(net, decimals)}


class PayrollService:
    def __init__(self, repo: Repository, finance):
        self.repo = repo
        self.finance = finance

    def prepare(self, month: str, entries: dict[int, dict] | None = None, role="admin") -> list[int]:
        """يعدّ كشف الشهر (مسودة). entries: employee_id → {qty, variable_amount, bonus, deduction}."""
        security.require(role, "payroll_lines", "c")
        entries = entries or {}
        ids = []
        for e in self.repo.select("employees", {"active": True}):
            if self.repo.count("payroll_lines", [("pay_month", "=", month), ("employee_id", "=", e["id"])]):
                continue
            cur = self.finance.currencies()[e["currency_id"]]
            line = compute_line(e, decimals=cur["decimals"], **entries.get(e["id"], {}))
            ids.append(self.repo.insert("payroll_lines", {"pay_month": month, "employee_id": e["id"],
                                                          "status": "draft", **line}))
        return ids

    def approve_run(self, month: str, user_id: int, role: str) -> list[dict]:
        """اعتماد الكشف: يُصدر سند صرف لكل موظف (يتبع دورة الاعتماد المالية)."""
        if role not in ("admin", "accountant"):
            raise PermissionDenied("اعتماد الرواتب للمحاسب أو المدير")
        cat = next((c for c in self.repo.select("expense_categories", {"name": "رواتب"})), None)
        out = []
        for ln in self.repo.select("payroll_lines", [("pay_month", "=", month), ("status", "=", "draft")]):
            emp = self.repo.get("employees", ln["employee_id"])
            v = self.finance.pay(ln["net"], emp["currency_id"], user_id, category_id=cat["id"] if cat else None,
                                 description=f"راتب {month} - {emp['name']}", role=role, employee_id=emp["id"])
            self.repo.update("payroll_lines", ln["id"], {"status": "paid", "voucher_id": v["id"]}, ln["version"])
            out.append(v)
        return out
