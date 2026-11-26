"""التقارير: الأرباح والخسائر، المتأخرات، الإشغال، كشوف الحساب، توزيع أرباح الملاك."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from ..data.base import Repository
from ..data.errors import ValidationError
from . import contracts as C
from .money import D, quantize
from .inventory import InventoryService


class ReportService:
    def __init__(self, repo: Repository, finance):
        self.repo = repo
        self.fin = finance

    def profit_loss(self, start: str, end: str) -> dict:
        """كل سند يُحوَّل بأسعار فترته (المقفلة مجمّدة والمفتوحة بالحالية). النتيجة بالعملة المفضلة."""
        pref = self.fin.preferred()
        income = expenses = Decimal(0)
        by_cat: dict[str, Decimal] = {}
        cats = {c["id"]: c for c in self.repo.select("expense_categories")}
        for v in self.repo.select("vouchers", [("vdate", ">=", start), ("vdate", "<=", end),
                                               ("status", "=", "approved")]):
            val = self.fin.convert_at(v["amount"], v["currency_id"], pref["id"], v["vdate"])
            if v["kind"] in ("receipt", "deposit_deduction"):
                income += val
            elif v["kind"] == "payment":
                cat = cats.get(v["category_id"])
                if v["owner_id"] or (cat and cat["kind"] == "owner"):
                    continue    # سحوبات الملاك توزيع أرباح لا مصروف
                expenses += val
                name = cat["name"] if cat else "أخرى"
                by_cat[name] = by_cat.get(name, Decimal(0)) + val
        return {"currency": pref["code"], "income": income, "expenses": expenses,
                "net": income - expenses, "expenses_by_category": by_cat}

    def overdue(self, today: date | None = None) -> list[dict]:
        today = today or date.today()
        out = []
        for c in self.repo.select("contracts", {"status": "active"}):
            for i in self.repo.select("installments", {"contract_id": c["id"]}):
                if i["status"] in ("paid", "cancelled"):
                    continue
                fee = D(i["late_fee"]) if not i["late_fee_waived"] else 0
                owed = C.installment_total(i) + fee - D(i["paid"])
                if owed > 0 and C.parse_date(i["due_date"]) < today:
                    out.append({"contract_id": c["id"], "contract_no": c["no"], "tenant_id": c["tenant_id"],
                                "installment_id": i["id"], "due_date": i["due_date"], "owed": owed,
                                "currency_id": c["currency_id"],
                                "days_late": (today - C.parse_date(i["due_date"])).days})
        return sorted(out, key=lambda r: r["due_date"])

    def occupancy(self) -> dict:
        result = InventoryService(self.repo).occupancy()
        result["pct"] = (Decimal(result["rented"]) * 100 / result["total"]).quantize(Decimal("0.1")) if result["total"] else Decimal(0)
        return result

    def expiring_contracts(self, within_days: int = 30, today: date | None = None) -> list[dict]:
        today = today or date.today()
        out = []
        for c in self.repo.select("contracts", {"status": "active"}):
            left = (C.parse_date(c["end_date"]) - today).days
            if 0 <= left <= within_days:
                out.append({**c, "days_left": left})
        return sorted(out, key=lambda r: r["days_left"])

    def tenant_statement(self, tenant_id: int) -> list[dict]:
        rows = []
        for v in self.repo.select("vouchers", [("tenant_id", "=", tenant_id), ("status", "=", "approved")],
                                  order="vdate"):
            rows.append({"date": v["vdate"], "no": v["no"], "kind": v["kind"], "amount": v["amount"],
                         "currency_id": v["currency_id"], "description": v["description"]})
        return rows

    def tenant_financials(self, tenant_id: int, today: date | None = None) -> dict:
        """Contract-by-contract receivables and deposit balances plus the tenant ledger."""
        today = today or date.today()
        contracts = self.repo.select("contracts", {"tenant_id": tenant_id}, order="id desc")
        contract_ids = {c["id"] for c in contracts}
        vouchers = [v for v in self.repo.select("vouchers", order="vdate desc")
                    if v.get("tenant_id") == tenant_id or v.get("contract_id") in contract_ids]
        rows = []
        for contract in contracts:
            installments = self.repo.select("installments", {"contract_id": contract["id"]})
            scheduled = paid = remaining = overdue = Decimal(0)
            for item in installments:
                if item["status"] == "cancelled":
                    continue
                late_fee = D(item["late_fee"]) if not item["late_fee_waived"] else Decimal(0)
                total = C.installment_total(item) + late_fee
                balance = max(Decimal(0), total - D(item["paid"]))
                scheduled += total
                paid += D(item["paid"])
                remaining += balance
                if C.parse_date(item["due_date"]) < today:
                    overdue += balance

            deposit_received = deposit_refunded = deposit_deducted = Decimal(0)
            for voucher in vouchers:
                if voucher.get("contract_id") != contract["id"] or voucher.get("status") != "approved":
                    continue
                amount = self.fin.convert_at(voucher["amount"], voucher["currency_id"],
                                             contract["currency_id"], voucher["vdate"])
                if voucher["kind"] == "deposit_in":
                    deposit_received += amount
                elif voucher["kind"] == "deposit_refund":
                    deposit_refunded += amount
                elif voucher["kind"] == "deposit_deduction":
                    deposit_deducted += amount
            # On evacuation, the deposit is applied to rent arrears before damages.
            # Reflect that credit in the outstanding account balance as well.
            applied_to_debt = min(remaining, deposit_deducted)
            remaining -= applied_to_debt
            overdue = max(Decimal(0), overdue - applied_to_debt)
            rows.append({"contract": contract, "scheduled": scheduled, "paid": paid,
                         "remaining": remaining, "overdue": overdue,
                         "deposit_applied_to_debt": applied_to_debt,
                         "deposit_expected": D(contract["deposit"]),
                         "deposit_due": max(Decimal(0), D(contract["deposit"]) - deposit_received),
                         "deposit_received": deposit_received, "deposit_refunded": deposit_refunded,
                         "deposit_deducted": deposit_deducted,
                         "deposit_held": max(Decimal(0), deposit_received - deposit_refunded - deposit_deducted)})
        return {"contracts": rows, "transactions": sorted(vouchers,
                key=lambda v: (str(v.get("vdate") or ""), str(v.get("no") or "")), reverse=True)}

    # ------------------------------------------------- الملاك
    def distribute_profit(self, start: str, end: str) -> dict:
        """مالك واحد: كل الصافي له. ملاك متعددون: بالحصص بعد عمولة إدارة اختيارية."""
        mode = (self.repo.select("settings", {"k": "owners_mode"}, limit=1) or [{"v": "single"}])[0]["v"]
        comm_rows = self.repo.select("settings", {"k": "management_commission_pct"}, limit=1)
        commission_pct = D(comm_rows[0]["v"]) if comm_rows else Decimal(0)
        pl = self.profit_loss(start, end)
        net = pl["net"]
        commission = quantize(net * commission_pct / 100, 2) if net > 0 else Decimal(0)
        distributable = net - commission
        owners = [o for o in self.repo.select("owners") if o["active"]]
        if mode == "single" or len(owners) <= 1:
            return {"mode": "single", "net": net, "commission": commission, "distributable": distributable,
                    "shares": [{"owner_id": owners[0]["id"] if owners else None, "pct": Decimal(100),
                                "amount": distributable}], "currency": pl["currency"]}
        total_pct = sum((D(o["share_pct"]) for o in owners), Decimal(0))
        if total_pct != 100:
            raise ValidationError(f"مجموع الحصص {total_pct}% ويجب أن يساوي 100%")
        shares, given = [], Decimal(0)
        for idx, o in enumerate(owners):
            amt = quantize(distributable * D(o["share_pct"]) / 100, 2)
            if idx == len(owners) - 1:           # آخر مالك يأخذ فرق التقريب
                amt = distributable - given
            given += amt
            draws = sum((self.fin.convert_at(d["amount"], d["currency_id"], self.fin.preferred()["id"], d["ddate"])
                         for d in self.repo.select("owner_draws", {"owner_id": o["id"]})), Decimal(0))
            shares.append({"owner_id": o["id"], "name": o["name"], "pct": D(o["share_pct"]), "amount": amt,
                           "draws": draws, "remaining": amt - draws})
        return {"mode": "multi", "net": net, "commission": commission, "distributable": distributable,
                "shares": shares, "currency": pl["currency"]}
