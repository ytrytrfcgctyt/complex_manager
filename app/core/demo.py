"""بيانات تجريبية اختيارية لمعاينة الشاشات (من الإعدادات). تُنشأ عبر الخدمات الحقيقية نفسها."""
from __future__ import annotations
from datetime import date, timedelta
from .contracts import ContractService, add_months
from .finance import FinanceService

NAMES = ["أحمد علي", "سارة حسن", "محمد كريم", "زينب جاسم", "علي حسين", "نور الهدى", "حيدر ناصر", "مريم عادل",
         "كرار فاضل", "هدى صباح", "يوسف رزاق", "ليلى مهدي"]


def load_demo(repo, user_id=None):
    if repo.count("units"):
        return False
    fin = FinanceService(repo)
    cs = ContractService(repo, fin)
    iqd = [c for c in repo.select("currencies") if c["code"] == "IQD"][0]["id"]
    types = {t["name"]: t["id"] for t in repo.select("unit_types")}
    floors = [f["id"] for f in repo.select("floors")]
    owner = repo.insert("owners", {"name": "المالك", "share_pct": 100})
    cx = repo.insert("complexes", {"name": "مجمع النخيل", "address": "بغداد", "owner_id": owner})
    bl = repo.insert("buildings", {"complex_id": cx, "name": "البناية A"})
    groups = {g: repo.insert("unit_groups", {"name": f"فئة {g}", "price_month": p, "price_day": p // 25,
                                             "price_night": p // 20, "price_hour": p // 200, "currency_id": iqd})
              for g, p in (("A", 650000), ("B", 500000), ("C", 400000))}
    units = []
    for i in range(1, 13):
        g = "ABC"[i % 3]
        price = repo.get("unit_groups", groups[g])["price_month"]
        units.append(repo.insert("units", {"building_id": bl, "code": f"A-{100 + i}", "type_id": types.get("شقة"),
                                           "floor_id": floors[min(i // 4, len(floors) - 1)], "group_id": groups[g],
                                           "rent_kind": "month", "price": price, "currency_id": iqd,
                                           "status": "vacant"}))
    today = date.today()
    for idx, uid in enumerate(units[:9]):
        t = repo.insert("tenants", {"name": NAMES[idx], "phone": f"0770{1000000 + idx * 1111}",
                                    "national_id": f"{19800000 + idx}"})
        start = add_months(today, -(idx % 6 + 1)).replace(day=1)
        u = repo.get("units", uid)
        cid = cs.create({"unit_id": uid, "tenant_id": t, "start_date": start.isoformat(), "rent_kind": "month",
                         "unit_count": 1, "unit_numbers": [1], "price": u["price"], "currency_id": iqd, "qty": 12, "service_fee": 80000,
                         "service_kind": "month", "deposit": u["price"], "grace_days": 5})
        cs.activate(cid)
        repo.update("units", uid, {"status": "rented"})
        if idx % 3 != 2:     # الثلث الأخير يبقى متأخراً
            for inst in repo.select("installments", {"contract_id": cid}, order="seq"):
                if inst["due_date"] <= today.isoformat():
                    total = int(float(inst["rent"]) + float(inst["tax"]) + float(inst["service"]))
                    fin.receive(total, iqd, user_id, installment_id=inst["id"], description="إيجار شهري")
    cat = {c["name"]: c["id"] for c in repo.select("expense_categories")}
    for n, a in (("كهرباء", 450000), ("ماء", 120000), ("صيانة", 300000)):
        fin.pay(a, iqd, user_id, category_id=cat[n], description=n)
    for n, k, b in (("أبو علي", "monthly_fixed", 600000), ("حارس الليل", "daily", 25000), ("فني صيانة", "hourly", 8000)):
        repo.insert("employees", {"name": n, "job": n, "pay_kind": k, "base_amount": b, "currency_id": iqd})
    repo.insert("maintenance", {"unit_id": units[1], "title": "تسرب مياه", "priority": "high", "status": "open",
                                "tech_name": "فني الصحية", "cost": 150000, "currency_id": iqd,
                                "opened": today.isoformat()})
    repo.insert("maintenance", {"unit_id": units[4], "title": "عطل مكيف", "priority": "normal", "status": "in_progress",
                                "tech_name": "فني التبريد", "cost": 90000, "currency_id": iqd,
                                "opened": today.isoformat()})
    return True
