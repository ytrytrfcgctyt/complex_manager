"""المالية: السندات، الصندوق، الاعتماد، الإلغاء، الفترات المقفلة، الجرد."""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from ..data.base import Repository
from ..data.errors import PeriodClosed, PermissionDenied, ValidationError
from ..data.ops import Batch
from . import security
from .money import D, convert, quantize

CASH_IN = ("receipt", "deposit_in", "opening")
CASH_OUT = ("payment", "deposit_refund")
INCOME_KINDS = ("receipt", "deposit_deduction")       # المستقطع من التأمين إيراد غير نقدي
PREFIX = {"receipt": "R-", "deposit_in": "D-", "opening": "O-", "payment": "P-",
          "deposit_refund": "F-", "deposit_deduction": "X-"}


def today_str() -> str:
    return date.today().isoformat()


class FinanceService:
    def __init__(self, repo: Repository):
        self.repo = repo

    # ------------------------------------------------- العملات والأسعار
    def currencies(self) -> dict[int, dict]:
        return {c["id"]: c for c in self.repo.select("currencies") if c["active"]}

    def preferred(self) -> dict:
        cur = self.currencies().values()
        return next((c for c in cur if c["is_preferred"]), next(c for c in cur if c["is_main"]))

    def rates_for(self, d: str | date) -> dict[int, Decimal]:
        """الفترة المقفلة تحتفظ بأسعارها المجمّدة، والمفتوحة تستعمل السعر الحالي."""
        d = str(d)[:10]
        p = self._period_row(d)
        if p and p["status"] == "closed" and p["rates"]:
            return {int(k): D(v) for k, v in json.loads(p["rates"]).items()}
        return {cid: D(c["rate"]) for cid, c in self.currencies().items()}

    def convert_at(self, amount, cur_id: int, to_id: int, d: str) -> Decimal:
        curs = self.currencies()
        rates = self.rates_for(d)
        src = {**curs[cur_id], "rate": rates.get(cur_id, curs[cur_id]["rate"])}
        dst = {**curs[to_id], "rate": rates.get(to_id, curs[to_id]["rate"])}
        return convert(amount, src, dst)

    # ------------------------------------------------- الفترات
    def _period_row(self, d: str):
        y, m = int(d[:4]), int(d[5:7])
        rows = self.repo.select("periods", [("pyear", "=", y), ("pmonth", "=", m)], limit=1)
        return rows[0] if rows else None

    def is_closed(self, d: str) -> bool:
        p = self._period_row(str(d)[:10])
        return bool(p and p["status"] == "closed")

    def _ensure_open(self, d: str):
        if self.is_closed(d):
            raise PeriodClosed(f"الفترة {str(d)[:7]} مقفلة")

    def close_period(self, year: int, month: int, user_id: int, role: str = "admin") -> int:
        if not security.can(role, "periods", "u") or role not in ("admin", "accountant"):
            raise PermissionDenied("إغلاق الفترة للمدير أو المحاسب")
        d = f"{year:04d}-{month:02d}-01"
        pending = self.repo.count("vouchers", [("vdate", ">=", d), ("vdate", "<", self._next_month(year, month)),
                                               ("status", "=", "pending")])
        if pending:
            raise ValidationError(f"يوجد {pending} سند بانتظار الاعتماد في هذه الفترة", code="pending")
        rates = {str(cid): str(c["rate"]) for cid, c in self.currencies().items()}
        row = self._period_row(d)
        data = {"status": "closed", "locked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "rates": json.dumps(rates)}
        if row:
            self.repo.update("periods", row["id"], data, row["version"])
            return row["id"]
        return self.repo.insert("periods", {"pyear": year, "pmonth": month, **data})

    def reopen_period(self, year: int, month: int, role: str):
        if role != "admin":
            raise PermissionDenied("إعادة فتح الفترة للمدير فقط")
        row = self._period_row(f"{year:04d}-{month:02d}-01")
        if row:
            self.repo.update("periods", row["id"], {"status": "open", "rates": None, "locked_at": None},
                             row["version"])

    @staticmethod
    def _next_month(y, m):
        return f"{y + (m == 12):04d}-{(m % 12) + 1:02d}-01"

    # ------------------------------------------------- إنشاء السندات
    def _voucher_batch(self, kind: str, amount, currency_id: int, vdate: str, user_id, status="approved",
                       **extra):
        amount = D(amount)
        if amount <= 0:
            raise ValidationError("المبلغ يجب أن يكون أكبر من صفر")
        cur = self.currencies()[currency_id]
        b = Batch()
        no = b.next_number("voucher_" + kind, PREFIX[kind], 4)
        vid = b.insert("vouchers", {
            "no": no, "kind": kind, "vdate": vdate, "currency_id": currency_id,
            "amount": quantize(amount, cur["decimals"]), "rate": self.rates_for(vdate).get(currency_id, cur["rate"]),
            "user_id": user_id, "status": status,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **extra})
        return b, vid

    def receive(self, amount, currency_id: int, user_id: int, installment_id: int | None = None,
                tenant_id: int | None = None, contract_id: int | None = None, description: str = "",
                vdate: str | None = None, kind: str = "receipt", role: str = "admin") -> dict:
        """سند قبض. إن ارتبط بقسط تُسجَّل الدفعة عليه بعد تحويلها لعملة العقد."""
        security.require(role, "vouchers", "c")
        vdate = vdate or today_str()
        self._ensure_open(vdate)
        b, vid = self._voucher_batch(kind, amount, currency_id, vdate, user_id, tenant_id=tenant_id,
                                     contract_id=contract_id, installment_id=installment_id,
                                     description=description)
        if installment_id and kind == "receipt":
            inst = self.repo.get("installments", installment_id)
            c = self.repo.get("contracts", inst["contract_id"])
            b.ops[1]["data"]["contract_id"] = c["id"]
            b.ops[1]["data"]["tenant_id"] = c["tenant_id"]
            paid_in_contract = self.convert_at(amount, currency_id, c["currency_id"], vdate)
            new_paid = D(inst["paid"]) + paid_in_contract
            fee = D(inst["late_fee"]) if not inst["late_fee_waived"] else 0
            total = D(inst["rent"]) + D(inst["tax"]) + D(inst["service"]) + fee
            b.update("installments", installment_id, {
                "paid": new_paid, "status": "paid" if new_paid >= total else "partial"}, inst["version"])
        res = self.repo.batch(b)
        return {"id": res[1], "no": res[0]}

    def receive_deposit(self, amount, currency_id, user_id, contract_id, **kw):
        c = self.repo.get("contracts", contract_id)
        return self.receive(amount, currency_id, user_id, contract_id=contract_id, tenant_id=c["tenant_id"],
                            kind="deposit_in", description=kw.pop("description", "تأمين (أمانة)"), **kw)

    def pay(self, amount, currency_id: int, user_id: int, category_id: int | None = None,
            description: str = "", vdate: str | None = None, role: str = "admin",
            owner_id=None, employee_id=None) -> dict:
        """سند صرف. الموظف يطلب فيبقى بانتظار الاعتماد، والمدير يُعتمد سنده فوراً.
        المحاسب يُعتمد سنده إن لم يتجاوز حد الاعتماد المحدد في الإعدادات."""
        security.require(role, "vouchers", "c")
        vdate = vdate or today_str()
        self._ensure_open(vdate)
        status = "approved" if self._can_self_approve(role, amount, currency_id, vdate) else "pending"
        b, vid = self._voucher_batch("payment", amount, currency_id, vdate, user_id, status=status,
                                     category_id=category_id, description=description,
                                     owner_id=owner_id, employee_id=employee_id)
        if status == "approved":
            b.ops[1]["data"]["approved_by"] = user_id
        res = self.repo.batch(b)
        return {"id": res[1], "no": res[0], "status": status}

    def _can_self_approve(self, role, amount, currency_id, vdate) -> bool:
        if role == "admin":
            return True
        if role != "accountant":
            return False
        rows = self.repo.select("settings", {"k": "approval_threshold"}, limit=1)
        limit = D(rows[0]["v"]) if rows else Decimal(0)
        if limit <= 0:
            return False
        main = next(c for c in self.currencies().values() if c["is_main"])
        return self.convert_at(amount, currency_id, main["id"], vdate) <= limit

    def approve(self, voucher_id: int, user_id: int, role: str):
        security.require(role, "vouchers", "a")
        v = self._voucher(voucher_id)
        if v["status"] != "pending":
            raise ValidationError("السند ليس بانتظار الاعتماد")
        self._ensure_open(v["vdate"])
        self.repo.update("vouchers", voucher_id, {"status": "approved", "approved_by": user_id}, v["version"])

    def cancel(self, voucher_id: int, reason: str, user_id: int, role: str):
        """إلغاء بدل الحذف. السبب إلزامي، ولا يُلغى سند في فترة مقفلة."""
        if role not in ("admin", "accountant"):
            raise PermissionDenied("الإلغاء للمحاسب أو المدير")
        if not (reason or "").strip():
            raise ValidationError("سبب الإلغاء إلزامي")
        v = self._voucher(voucher_id)
        if v["status"] == "cancelled":
            raise ValidationError("السند ملغى مسبقاً")
        self._ensure_open(v["vdate"])
        b = Batch()
        b.update("vouchers", voucher_id, {"status": "cancelled", "cancel_reason": reason}, v["version"])
        if v["kind"] == "receipt" and v["installment_id"] and v["status"] == "approved":
            inst = self.repo.get("installments", v["installment_id"])
            c = self.repo.get("contracts", inst["contract_id"])
            back = self.convert_at(v["amount"], v["currency_id"], c["currency_id"], v["vdate"])
            paid = max(Decimal(0), D(inst["paid"]) - back)
            b.update("installments", inst["id"], {"paid": paid, "status": "partial" if paid > 0 else "due"},
                     inst["version"])
        self.repo.batch(b)

    def hard_delete(self, voucher_id: int, role: str):
        """الحذف النهائي بموافقة المدير حصراً (يبقى أثره في سجل التدقيق)."""
        if role != "admin":
            raise PermissionDenied("الحذف النهائي للمدير فقط")
        v = self._voucher(voucher_id)
        self._ensure_open(v["vdate"])
        self.repo.delete("vouchers", voucher_id)

    def settle_deposit(self, contract: dict, refund, deducted, user_id=None, today=None) -> list[dict]:
        today = str(today or today_str())[:10]
        out = []
        if D(deducted) > 0:
            b, vid = self._voucher_batch("deposit_deduction", deducted, contract["currency_id"], today, user_id,
                                         contract_id=contract["id"], tenant_id=contract["tenant_id"],
                                         description="مستقطع من التأمين")
            out.append(self.repo.batch(b)[0])
        if D(refund) > 0:
            b, vid = self._voucher_batch("deposit_refund", refund, contract["currency_id"], today, user_id,
                                         contract_id=contract["id"], tenant_id=contract["tenant_id"],
                                         description="إعادة التأمين")
            out.append(self.repo.batch(b)[0])
        return out

    def _voucher(self, vid):
        v = self.repo.get("vouchers", vid)
        if not v:
            raise ValidationError("السند غير موجود")
        return v

    # ------------------------------------------------- الصندوق
    def balances(self, upto: str | None = None) -> dict[int, Decimal]:
        """رصيد الصندوق لكل عملة (السندات المعتمدة فقط)."""
        where = [("status", "=", "approved")]
        if upto:
            where.append(("vdate", "<=", upto))
        bal: dict[int, Decimal] = {cid: Decimal(0) for cid in self.currencies()}
        for v in self.repo.select("vouchers", where):
            if v["kind"] in CASH_IN:
                bal[v["currency_id"]] = bal.get(v["currency_id"], Decimal(0)) + v["amount"]
            elif v["kind"] in CASH_OUT:
                bal[v["currency_id"]] = bal.get(v["currency_id"], Decimal(0)) - v["amount"]
        return bal

    def total_preferred(self, today: str | None = None) -> Decimal:
        today = today or today_str()
        pref = self.preferred()
        return sum((self.convert_at(a, cid, pref["id"], today) for cid, a in self.balances().items()),
                   Decimal(0))

    def cash_count(self, currency_id: int, actual, user_id: int) -> dict:
        """جرد الصندوق: الرصيد الفعلي مقابل الدفتري مع تسجيل الفرق."""
        book = self.balances().get(currency_id, Decimal(0))
        diff = D(actual) - book
        cid = self.repo.insert("cash_counts", {"cdate": today_str(), "currency_id": currency_id,
                                               "book_balance": book, "actual": D(actual), "diff": diff,
                                               "user_id": user_id})
        return {"id": cid, "book": book, "actual": D(actual), "diff": diff}
