"""شاشات الجوال: رئيسية، وحدات، عقود، مالية، تحصيل، المزيد (قوائم بطاقات بدل الجداول)."""
from __future__ import annotations
from datetime import date
from decimal import Decimal
import flet as ft
from .. import kit
from ..tokens import c
from .common import *
from ...core.money import D, fmt
from ...core.inventory import InventoryService
from . import money_views as MV


def m_dashboard(app):
    repo = app.repo
    if not repo.count("units"):
        return kit.page_body([empty_state(app)])
    over = app.rep.overdue(); occ = app.rep.occupancy()
    acts = []
    for v in repo.select("vouchers", order="id desc", limit=5):
        pos = v["kind"] in MV.IN_KINDS
        acts.append(ft.Row([kit.text("+" if pos else "−", 18, "bold", color=c("ok") if pos else c("danger")), ft.Column([kit.text(v["description"] or v["no"], 14), kit.muted(f"{v['no']} · {v['vdate']}", 12)], spacing=0, expand=True),
                            kit.text(money(app, v["amount"], v["currency_id"]), 13, "bold")]))
    return kit.page_body([kit.card(ft.Column([kit.muted("رصيد الصندوق"), kit.text(money(app, app.fin.total_preferred()), 28, "bold")], spacing=4)),
                          app.announcement_banner() or ft.Container(),
                          ft.Row([kit.kpi("المتأخرات", str(len(over)), "", c("danger")), kit.kpi("الإشغال", f"{occ['pct']}%", f"{occ['rented']}/{occ['total']}")], spacing=10),
                          kit.section("آخر الحركات", ft.Column(acts, spacing=10), ft.TextButton("عرض الكل", on_click=lambda e: app.go("m_finance")))])


def m_units(app):
    st = app.state.setdefault("m_units", {"q": "", "s": "all"})
    repo = app.repo
    tn = {t["id"]: t["name"] for t in repo.select("tenants")}
    act = {}
    for contract in repo.select("contracts", {"status": "active"}):
        act.setdefault(contract["unit_id"], []).append(contract["tenant_id"])
    units = repo.select("units", order="code")
    stock = InventoryService(repo).snapshot(units)
    from ...i18n import matches
    cards = []
    for u in units:
        state = stock[u["id"]]
        if st["s"] != "all" and state[st["s"]] <= 0 or (st["q"] and not matches(st["q"], u["code"])):
            continue
        status_line = " · ".join(f"{label} {state[key]}" for key, label in
                                 (("vacant", "شاغر"), ("rented", "مؤجر"), ("maintenance", "صيانة"), ("reserved", "محجوز"))
                                 if state[key])
        tenant_ids = set(act.get(u["id"], []))
        tenant_names = sorted({tn.get(tid, "") for tid in tenant_ids if tn.get(tid)})
        tenant_summary = "، ".join(tenant_names[:2]) + (f" +{len(tenant_names) - 2}" if len(tenant_names) > 2 else "")
        cards.append(kit.card(ft.Row([ft.Column([kit.text(u["code"], 16, "bold"),
                                                  kit.muted(f"العدد: {state['total']} · المتاح: {state['vacant']}"),
                                                  kit.muted(status_line),
                                                  kit.muted(tenant_summary or "—")], spacing=2, expand=True),
                                      ft.Column([kit.text(money(app, u["price"], u["currency_id"]), 13, "bold", color=c("primary"))],
                                                horizontal_alignment=ft.CrossAxisAlignment.END, spacing=4)]), padding=12))
    keys = ["all", "rented", "vacant", "maintenance", "reserved"]
    q = kit.field("بحث عن وحدة", st["q"], on_change=lambda e: st.update(q=e.control.value)); q.on_submit = lambda e: app.refresh()
    return kit.page_body([q, kit.tabs(["الكل", "مؤجرة", "شاغرة", "صيانة", "محجوزة"], keys.index(st["s"]), lambda i: (st.update(s=keys[i]), app.refresh())), *(cards or [empty_state(app)])])


def m_contracts(app):
    un = {u["id"]: u["code"] for u in app.repo.select("units")}; tn = {t["id"]: t["name"] for t in app.repo.select("tenants")}
    cards = [kit.card(ft.Column([ft.Row([kit.text(x["no"], 15, "bold"), status_badge(CONTRACT_STATUS, x["status"])], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                                 kit.muted(f"{un.get(x['unit_id'], '')} · {tn.get(x['tenant_id'], '')}"), kit.muted(f"ينتهي {x['end_date']}"),
                                 kit.text(money(app, x["price"], x["currency_id"]), 14, "bold")], spacing=4), padding=12) for x in app.repo.select("contracts", order="id desc", limit=100)]
    return kit.page_body(cards or [empty_state(app, "لا عقود")])


def m_finance(app):
    bal = app.fin.balances()
    cards = [kit.kpi(app.cur[k]["code"], fmt(v, int(app.cur[k]["decimals"])), "") for k, v in bal.items()]
    rows = []
    for v in app.repo.select("vouchers", order="id desc", limit=40):
        pos = v["kind"] in MV.IN_KINDS
        rows.append(kit.card(ft.Row([ft.Column([kit.text(v["no"], 14, "bold"), kit.muted(v["description"] or "", 12)], spacing=0, expand=True),
                                     kit.text(("+ " if pos else "− ") + money(app, v["amount"], v["currency_id"]), 13, "bold", color=c("ok") if pos else c("danger"))]), padding=12))
    return kit.page_body([ft.Row(cards, spacing=10, wrap=True), kit.button("تحصيل دفعة", lambda e: app.go("m_collect")), *rows])


def m_collect(app):
    """تحصيل سريع للمحصّل: يختار قسطاً متأخراً ويُصدر سند قبض."""
    tn = {t["id"]: t["name"] for t in app.repo.select("tenants")}
    cards = []
    for o in app.rep.overdue():
        cards.append(kit.card(ft.Row([ft.Column([kit.text(tn.get(o["tenant_id"], ""), 15, "bold"), kit.muted(f"{o['contract_no']} · متأخر {o['days_late']} يوماً", 12)], spacing=0, expand=True),
                                      ft.Column([kit.text(money(app, o["owed"], o["currency_id"]), 14, "bold", color=c("danger")),
                                                 kit.button("تحصيل", lambda e, o=o: MV._voucher_dialog(app, "receipt", o["installment_id"]))], horizontal_alignment=ft.CrossAxisAlignment.END, spacing=4)]), padding=12))
    return kit.page_body(cards or [kit.card(kit.muted("لا متأخرات 🎉"))])


def m_more(app):
    mode = {"local": "محلي", "hosted": "مستضاف", "network": "شبكي"}[app.cfg["mode"]]
    lic = app.license_state
    items = [("اللغة", "العربية", lambda: app.go("settings", tab=1)), ("المظهر", "ملوّن · ليلي · مضيء", lambda: app.go("settings", tab=1)), ("نمط الاتصال", mode, lambda: app.go("settings", tab=4)),
             ("الترخيص", (lic.status if lic else "—"), lambda: app.go("settings", tab=5)), ("المستأجرون", "", lambda: app.go("tenants")), ("الصيانة", "", lambda: app.go("maintenance")),
             ("التقارير", "", lambda: app.go("reports")), ("الإشعارات", "", lambda: app.go("notifications")), ("الحجوزات", "", lambda: app.go("calendar"))]
    rows = [ft.Container(ft.Row([kit.text(a, 15), kit.muted(b)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN), padding=14, ink=True, on_click=lambda e, f=f: f(), bgcolor=c("card"), border_radius=12) for a, b, f in items]
    return kit.page_body([*rows, kit.info_box("على الجوال يتوفر النمطان المحلي والمستضاف فقط. النمط الشبكي للحاسوب."), kit.button("تسجيل الخروج", lambda e: app.logout(), "danger")])
