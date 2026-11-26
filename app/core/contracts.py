"""العقود: جدول الاستحقاق، الغرامات، التجديد، الملاحق، الإنهاء وتصفية التأمين."""
from __future__ import annotations

import calendar
import json
from datetime import date, datetime, timedelta
from decimal import Decimal

from ..data.base import Repository
from ..data.errors import PermissionDenied, ValidationError
from ..data.ops import Batch
from . import security
from .inventory import InventoryService
from .unit_numbers import available_unit_numbers, parse_unit_numbers
from .money import D, quantize

RENT_KINDS = ("month", "day", "night", "hour")


# ------------------------------------------------------------------ دوال نقية
def parse_date(s) -> date:
    if isinstance(s, date):
        return s
    return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def end_date_for(start, kind: str, qty: int) -> date:
    s = parse_date(start)
    if kind == "month":
        return add_months(s, qty) - timedelta(days=1)
    if kind in ("day", "night"):
        return s + timedelta(days=qty)
    return s  # hour


def build_installments(c: dict, decimals: int = 0) -> list[dict]:
    """جدول الاستحقاق. الإيجار الشهري: قسط لكل شهر. اليومي/الليلة/الساعة: قسط واحد."""
    kind, qty = c["rent_kind"], int(c.get("qty") or 1)
    price, tax_pct, fee = D(c["price"]), D(c.get("tax_pct")), D(c.get("service_fee"))
    start = parse_date(c["start_date"])
    out = []
    if kind == "month":
        for i in range(qty):
            rent = quantize(price, decimals)
            out.append({"seq": i + 1, "due_date": add_months(start, i).isoformat(), "rent": rent,
                        "tax": quantize(rent * tax_pct / 100, decimals),
                        "service": quantize(fee, decimals), "paid": 0, "status": "due"})
    else:
        rent = quantize(price * qty, decimals)
        svc = fee * qty if c.get("service_kind") == "daily" and kind in ("day", "night") else fee
        out.append({"seq": 1, "due_date": start.isoformat(), "rent": rent,
                    "tax": quantize(rent * tax_pct / 100, decimals),
                    "service": quantize(svc, decimals), "paid": 0, "status": "due"})
    return out


def installment_total(i: dict) -> Decimal:
    return D(i["rent"]) + D(i["tax"]) + D(i["service"])


def late_fee(i: dict, c: dict, today: date, decimals: int = 0) -> Decimal:
    """غرامة التأخير: اختيارية، بعد فترة السماح، وتسقط ببراءة الذمة."""
    if not c.get("late_fee_enabled") or i.get("late_fee_waived"):
        return Decimal(0)
    remaining = installment_total(i) - D(i.get("paid"))
    if remaining <= 0:
        return Decimal(0)
    if today <= parse_date(i["due_date"]) + timedelta(days=int(c.get("grace_days") or 0)):
        return Decimal(0)
    val = D(c.get("late_fee_value"))
    fee = val if c.get("late_fee_type") == "fixed" else remaining * val / 100
    return quantize(fee, decimals)


def installment_status(i: dict, today: date, grace: int = 0) -> str:
    total = installment_total(i) + (D(i.get("late_fee")) if not i.get("late_fee_waived") else 0)
    paid = D(i.get("paid"))
    if paid >= total and total > 0:
        return "paid"
    if paid > 0:
        return "partial"
    return "overdue" if today > parse_date(i["due_date"]) + timedelta(days=grace) else "due"


def settle_deposit(deposit, deductions: list[tuple[str, Decimal]]) -> tuple[Decimal, Decimal]:
    """التأمين أمانة: يُعاد بعد خصم المتأخرات والأضرار. المخصوم يتحول إلى إيراد.
    يعيد (المبلغ المُعاد، المستقطع)."""
    dep = D(deposit)
    ded = sum((D(a) for _, a in deductions), Decimal(0))
    if ded > dep:
        # المستقطع لا يتجاوز التأمين؛ الزيادة تبقى ديناً على المستأجر
        return Decimal(0), dep
    return dep - ded, ded


# ------------------------------------------------------------------ الخدمة
class ContractService:
    def __init__(self, repo: Repository, finance=None):
        self.repo = repo
        self.finance = finance

    def _currency(self, cid):
        return self.repo.get("currencies", cid) or {"decimals": 0}

    def _overlaps(self, unit_id, start, end, ignore_id=None) -> bool:
        s, e = parse_date(start), parse_date(end)
        for c in self.repo.select("contracts", [("unit_id", "=", unit_id), ("status", "in", ["active", "draft"])]):
            if ignore_id and c["id"] == ignore_id:
                continue
            if c["start_date"] and c["end_date"] and parse_date(c["start_date"]) <= e and parse_date(c["end_date"]) >= s:
                return True
        return False

    def create(self, data: dict, role: str = "admin") -> int:
        """ينشئ عقداً (مسودة) مع جدول الاستحقاق في معاملة واحدة. السعر يُنسخ من الفئة ويمكن تعديله."""
        security.require(role, "contracts", "c")
        for f in ("unit_id", "tenant_id", "start_date", "rent_kind", "price", "currency_id"):
            if not data.get(f):
                raise ValidationError(f"الحقل مطلوب: {f}")
        if data["rent_kind"] not in RENT_KINDS:
            raise ValidationError("نوع تأجير غير معروف")
        qty = int(data.get("qty") or 1)
        unit_count = int(data.get("unit_count") or 1)
        unit_id = int(data["unit_id"])
        inventory = InventoryService(self.repo)
        inventory.require_available(unit_id, unit_count)
        numbers = parse_unit_numbers(data.get("unit_numbers"))
        unit = self.repo.get("units", unit_id)
        if len(numbers) != unit_count:
            raise ValidationError("عدد أرقام الوحدات يجب أن يساوي عدد الوحدات المؤجرة")
        if any(number > int(unit.get("quantity") or 1) for number in numbers):
            raise ValidationError("رقم الوحدة المختار يتجاوز أرقام الوحدات المسجلة")
        available = set(available_unit_numbers(self.repo, unit_id, unit["quantity"],
                                                inventory.snapshot([unit])[unit_id]))
        if any(number not in available for number in numbers):
            raise ValidationError("أحد أرقام الوحدات المختارة مؤجر أو محجوز أو تحت الصيانة")
        data = dict(data, qty=qty, unit_count=unit_count,
                    unit_numbers=json.dumps(numbers, ensure_ascii=False))
        data.setdefault("end_date", end_date_for(data["start_date"], data["rent_kind"], qty).isoformat())
        dec = int(self._currency(data["currency_id"]).get("decimals", 0))
        b = Batch()
        no = b.next_number("contract", "C-" + parse_date(data["start_date"]).strftime("%Y") + "-", 4)
        cid = b.insert("contracts", {**data, "no": no, "status": data.get("status", "draft")})
        for inst in build_installments(data, dec):
            b.insert("installments", {**inst, "contract_id": cid})
        return self.repo.batch(b)[1]

    def activate(self, contract_id: int, role: str = "admin"):
        security.require(role, "contracts", "u")
        c = self._get(contract_id)
        if c["status"] != "draft":
            raise ValidationError("العقد ليس مسودة")
        b = Batch()
        b.update("contracts", contract_id, {"status": "active"}, c["version"])
        b.update("units", c["unit_id"], {"status": "rented"})
        self.repo.batch(b)

    def delete(self, contract_id: int, role: str = "admin"):
        """Delete a contract with no financial history and release its capacity."""
        security.require(role, "contracts", "d")
        contract = self._get(contract_id)
        installments = self.repo.select("installments", {"contract_id": contract_id})
        vouchers = self.repo.select("vouchers", {"contract_id": contract_id})
        if not vouchers:
            voucher_installments = {v["installment_id"] for v in self.repo.select("vouchers")
                                    if v.get("installment_id") is not None}
            vouchers = [i for i in installments if D(i.get("paid")) > 0 or i["id"] in voucher_installments]
        if vouchers:
            raise ValidationError("لا يمكن حذف عقد مرتبط بسند قبض أو قسط مدفوع؛ استخدم إجراء الإخلاء لحفظ الأثر المالي")
        if self.repo.select("contracts", {"renewed_from": contract_id}):
            raise ValidationError("لا يمكن حذف عقد له عقد مجدد مرتبط به")

        unit = self.repo.get("units", contract["unit_id"])
        counts = InventoryService(self.repo).snapshot([unit])[unit["id"]]
        count = int(contract.get("unit_count") or 1)
        today = date.today().isoformat()
        started = str(contract.get("start_date") or "")[:10] <= today
        not_expired = str(contract.get("end_date") or "9999-12-31")[:10] >= today
        rented_after = counts["rented"] - (count if contract["status"] == "active" and started else 0)
        reserved_after = counts["reserved"] - (count if not_expired and contract["status"] in ("active", "draft")
                                                and (contract["status"] == "draft" or not started) else 0)
        status = ("rented" if rented_after > 0 else "reserved" if reserved_after > 0 else
                  "maintenance" if counts["maintenance"] > 0 else "vacant")

        batch = Batch()
        for amendment in self.repo.select("contract_amendments", {"contract_id": contract_id}):
            batch.delete("contract_amendments", amendment["id"])
        for installment in installments:
            batch.delete("installments", installment["id"])
        for booking in self.repo.select("bookings", {"contract_id": contract_id}):
            batch.update("bookings", booking["id"], {"contract_id": None}, booking["version"])
        batch.delete("contracts", contract_id)
        batch.update("units", unit["id"], {"status": status}, unit["version"])
        self.repo.batch(batch)

    def renew(self, contract_id: int, qty: int | None = None, new_price=None,
              increase_pct=None, increase_amount=None, role: str = "admin") -> int:
        """تجديد: عقد جديد مرتبط بالقديم لحفظ التاريخ. الزيادة بنسبة أو بمبلغ أو سعر جديد."""
        security.require(role, "contracts", "c")
        old = self._get(contract_id)
        price = D(old["price"])
        if new_price is not None:
            price = D(new_price)
        elif increase_pct is not None:
            price = price * (1 + D(increase_pct) / 100)
        elif increase_amount is not None:
            price = price + D(increase_amount)
        dec = int(self._currency(old["currency_id"]).get("decimals", 0))
        start = parse_date(old["end_date"]) + timedelta(days=1)
        qty = int(qty or old["qty"])
        keep = ("unit_id", "tenant_id", "unit_count", "unit_numbers", "rent_kind", "currency_id", "tax_pct", "service_fee", "service_kind",
                "deposit", "grace_days", "late_fee_enabled", "late_fee_type", "late_fee_value",
                "collector_id", "branch_id")
        data = {k: old[k] for k in keep}
        data.update({"start_date": start.isoformat(), "price": quantize(price, dec), "qty": qty,
                     "renewed_from": old["id"], "status": "active"})
        data["end_date"] = end_date_for(start, data["rent_kind"], qty).isoformat()
        b = Batch()
        no = b.next_number("contract", "C-" + start.strftime("%Y") + "-", 4)
        cid = b.insert("contracts", {**data, "no": no})
        for inst in build_installments(data, dec):
            b.insert("installments", {**inst, "contract_id": cid})
        b.update("contracts", old["id"], {"status": "renewed"}, old["version"])
        return self.repo.batch(b)[1]

    def amend_price(self, contract_id: int, effective_date: str, new_price, note: str = "",
                    role: str = "admin"):
        """ملحق عقد: يغيّر القسط للأقساط غير المدفوعة من تاريخ السريان فقط."""
        security.require(role, "contracts", "u")
        c = self._get(contract_id)
        dec = int(self._currency(c["currency_id"]).get("decimals", 0))
        eff = parse_date(effective_date)
        b = Batch()
        b.insert("contract_amendments", {"contract_id": contract_id, "effective_date": eff.isoformat(),
                                         "new_price": new_price, "note": note})
        for i in self.repo.select("installments", {"contract_id": contract_id}, order="seq"):
            if parse_date(i["due_date"]) >= eff and D(i["paid"]) == 0:
                rent = quantize(new_price, dec)
                b.update("installments", i["id"], {
                    "rent": rent, "tax": quantize(rent * D(c["tax_pct"]) / 100, dec)}, i["version"])
        b.update("contracts", contract_id, {"price": new_price}, c["version"])
        self.repo.batch(b)

    def evacuate(self, contract_id: int, damages=0, finance=None, user_id=None,
                 role: str = "admin", today: date | None = None) -> dict:
        """إخلاء: متأخرات وأضرار تُخصم من التأمين، والمُعاد بسند صرف، والمستقطع إيراد."""
        security.require(role, "contracts", "u")
        fin = finance or self.finance
        today = today or date.today()
        c = self._get(contract_id)
        dec = int(self._currency(c["currency_id"]).get("decimals", 0))
        unpaid = Decimal(0)
        b = Batch()
        for i in self.repo.select("installments", {"contract_id": contract_id}):
            if parse_date(i["due_date"]) > today and D(i["paid"]) == 0:
                b.update("installments", i["id"], {"status": "cancelled"}, i["version"])
                continue
            fee = D(i["late_fee"]) or late_fee(i, c, today, dec)
            owed = installment_total(i) + (fee if not i["late_fee_waived"] else 0) - D(i["paid"])
            if owed > 0:
                unpaid += owed
        deductions = [("arrears", unpaid), ("damages", D(damages))]
        refund, deducted = settle_deposit(c["deposit"], deductions)
        b.update("contracts", contract_id, {"status": "terminated"}, c["version"])
        b.update("units", c["unit_id"], {"status": "vacant"})
        self.repo.batch(b)
        vouchers = []
        if fin and (refund > 0 or deducted > 0):
            vouchers = fin.settle_deposit(c, refund, deducted, user_id=user_id, today=today)
        return {"refund": refund, "deducted": deducted, "arrears": unpaid,
                "remaining_debt": max(Decimal(0), unpaid + D(damages) - D(c["deposit"])),
                "vouchers": vouchers}

    def waive_late_fee(self, installment_id: int, reason: str, user_id: int, role: str):
        """براءة ذمة من الغرامة: بقرار المدير فقط، وبسبب إلزامي."""
        if role != "admin":
            raise PermissionDenied("براءة الذمة للمدير حصراً")
        if not reason.strip():
            raise ValidationError("السبب إلزامي")
        i = self.repo.get("installments", installment_id)
        self.repo.update("installments", installment_id,
                         {"late_fee_waived": True, "waived_by": user_id, "waive_reason": reason},
                         i["version"])

    def refresh_statuses(self, today: date | None = None) -> int:
        """يحدّث حالة الأقساط والغرامات (يُستدعى عند فتح التطبيق وبشكل دوري)."""
        today = today or date.today()
        n = 0
        b = Batch()
        for c in self.repo.select("contracts", {"status": "active"}):
            dec = int(self._currency(c["currency_id"]).get("decimals", 0))
            for i in self.repo.select("installments", {"contract_id": c["id"]}):
                if i["status"] in ("paid", "cancelled"):
                    continue
                fee = late_fee(i, c, today, dec)
                st = installment_status({**i, "late_fee": fee}, today, int(c["grace_days"] or 0))
                if st != i["status"] or fee != D(i["late_fee"]):
                    b.update("installments", i["id"], {"status": st, "late_fee": fee}, i["version"])
                    n += 1
        if len(b):
            self.repo.batch(b)
        return n

    def _get(self, cid):
        c = self.repo.get("contracts", cid)
        if not c:
            raise ValidationError("العقد غير موجود")
        return c
