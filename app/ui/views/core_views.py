"""لوحة التحكم، الوحدات، المستأجرون، العقود والإخلاء، تقويم الحجز."""
from __future__ import annotations
from datetime import date, datetime, timedelta
from decimal import Decimal
import flet as ft
from .. import kit
from ..tokens import c
from .common import *
from ...core.money import D, fmt
from ...core import security
from ...core.inventory import InventoryService
from ...core.unit_numbers import parse_unit_numbers


# ------------------------------------------------------------------ لوحة التحكم
def dashboard(app):
    repo, rep = app.repo, app.rep
    if not repo.count("units"):
        return kit.page_body([kit.header("لوحة التحكم", today_label()), empty_state(app)])
    # Wrap rows need bounded children. Combining wrap=True with flex expansion can
    # leave the dashboard body unlaid out on some Flet/Flutter versions.
    content_width = max(320, (app.raw.width or 1200) - 248 - 64)
    kpi_width = max(150, (content_width - 48) / 4)
    bal = app.fin.balances()
    pref = app.pref
    month_start = date.today().replace(day=1).isoformat()
    pl = rep.profit_loss(month_start, date.today().isoformat())
    over = rep.overdue()
    owed_total = sum((app.fin.convert_at(o["owed"], o["currency_id"], pref["id"], date.today().isoformat()) for o in over), Decimal(0))
    occ = rep.occupancy()
    cash_note = " · ".join(f"{app.cur[k]['code']}: {fmt(v, int(app.cur[k]['decimals']))}" for k, v in bal.items()
                           if k != pref["id"] and v) or "—"
    kpis = ft.Row([
        kit.kpi("رصيد الصندوق", money(app, app.fin.total_preferred()), cash_note, width=kpi_width),
        kit.kpi("إيرادات الشهر", money(app, pl["income"]), f"المصروفات: {money(app, pl['expenses'])}", c("ok"), width=kpi_width),
        kit.kpi("المتأخرات", money(app, owed_total), f"{len({o['tenant_id'] for o in over})} مستأجرين متأخرين", c("danger"), width=kpi_width),
        kit.kpi("نسبة الإشغال", f"{occ['pct']}%", f"{occ['rented']} مؤجرة من {occ['total']}", width=kpi_width),
    ], spacing=16, wrap=True)

    # مخطط 6 أشهر بأعمدة بسيطة
    months, inc, exp = [], [], []
    today = date.today()
    for i in range(5, -1, -1):
        y, m = today.year, today.month - i
        while m <= 0:
            y, m = y - 1, m + 12
        s = date(y, m, 1)
        e = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        r = rep.profit_loss(s.isoformat(), e.isoformat())
        months.append(MONTHS[m - 1]); inc.append(float(r["income"])); exp.append(float(r["expenses"]))
    mx = max(inc + exp + [1])
    bars = ft.Row([ft.Column([ft.Row([ft.Container(width=14, height=max(2, 150 * a / mx), bgcolor=c("primary"), border_radius=4),
                                      ft.Container(width=14, height=max(2, 150 * b / mx), bgcolor=c("accent"), border_radius=4)],
                                     vertical_alignment=ft.CrossAxisAlignment.END, spacing=4, height=156),
                              kit.muted(mn, 11)], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4)
                   for mn, a, b in zip(months, inc, exp)], alignment=ft.MainAxisAlignment.SPACE_AROUND)
    legend = ft.Row([kit.badge("إيرادات", "ok"), kit.badge("مصروفات", "warn")], spacing=6)
    chart = kit.section("الإيرادات والمصروفات - آخر 6 أشهر", ft.Column([legend, bars], spacing=10))

    # حالة الوحدات
    cells = []
    unit_rows = repo.select("units", order="code")
    unit_stock = InventoryService(repo).snapshot(unit_rows)
    for u in unit_rows:
        stock = unit_stock[u["id"]]
        wash = c("ok_bg") if stock["vacant"] else c("info_bg") if stock["rented"] else c("warn_bg")
        cell = ft.Column([kit.text(u["code"], 12, "mid"), kit.muted(f"متاح {stock['vacant']}/{stock['total']}", 10)],
                         spacing=1, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        cells.append(ft.Container(cell, bgcolor=wash, border_radius=8, padding=8, width=82,
                                  alignment=ft.alignment.center, ink=True, on_click=lambda e: app.go("units")))
    legend2 = ft.Row([kit.badge("متاح", "ok"), kit.badge("مؤجر", "info"), kit.badge("صيانة/حجز", "warn")], spacing=6)
    units_card = kit.section("حالة الوحدات", ft.Column([legend2, ft.Row(cells, wrap=True, spacing=6, run_spacing=6)], spacing=10))

    ucode = {u["id"]: u["code"] for u in repo.select("units")}
    tname = {t["id"]: t["name"] for t in repo.select("tenants")}
    exp_rows = []
    for x in rep.expiring_contracts(30)[:6]:
        exp_rows.append([ucode.get(x["unit_id"], ""), tname.get(x["tenant_id"], ""), x["end_date"], f"{x['days_left']} يوم"])
    expiring = kit.section("عقود قريبة الانتهاء", kit.table(["الوحدة", "المستأجر", "ينتهي", "المتبقي"], exp_rows, "لا عقود قريبة الانتهاء"),
                           ft.TextButton("عرض الكل", on_click=lambda e: app.go("contracts")))

    acts = []
    for v in repo.select("vouchers", order="id desc", limit=6):
        sign = "+" if v["kind"] in ("receipt", "deposit_in", "opening") else "−"
        col = c("ok") if sign == "+" else c("danger")
        acts.append(ft.Row([ft.Container(kit.text(sign, 18, "bold", color=col), width=28),
                            ft.Column([kit.text(v["description"] or v["no"], 14), kit.muted(f"{v['no']} · {v['vdate']}", 12)], spacing=0, expand=True),
                            kit.text(money(app, v["amount"], v["currency_id"]), 14, "bold", color=col)]))
    recent = kit.section("آخر الحركات", ft.Column(acts or [kit.muted("لا حركات")], spacing=10),
                         ft.TextButton("سجل الحركات", on_click=lambda e: app.go("finance")))
    banner = app.announcement_banner()
    chart_width = max(320, (content_width - 16) * 0.6)
    side_width = max(260, content_width - chart_width - 16)
    return kit.page_body([x for x in [banner, kpis, ft.Row([ft.Container(chart, width=chart_width), ft.Container(units_card, width=side_width)], spacing=16, wrap=True, vertical_alignment=ft.CrossAxisAlignment.START),
                                      ft.Row([ft.Container(expiring, width=chart_width), ft.Container(recent, width=side_width)], spacing=16, wrap=True, vertical_alignment=ft.CrossAxisAlignment.START)] if x is not None])


# ------------------------------------------------------------------ الوحدات
def units(app):
    st = app.state.setdefault("units", {"q": "", "status": "all"})
    repo = app.repo
    all_units = repo.select("units", order="code")
    if not all_units:
        welcome = kit.card(ft.Column([
            ft.Container(ft.Icon(ft.Icons.APARTMENT, size=38, color=c("primary")),
                         bgcolor=c("ok_bg"), border_radius=18, padding=18),
            kit.text("ابدأ بإضافة أول وحدة", 19, "bold"),
            kit.muted("سجّل وحدات العقار لتتابع العدد والإشغال والأسعار من مكان واحد."),
            _unit_form_button(app),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12), padding=32)
        return kit.page_body([kit.header("الوحدات", "إدارة الوحدات والإشغال والتسعير"), welcome])

    types = {t["id"]: t["name"] for t in repo.select("unit_types")}
    floors = {f["id"]: f["name"] for f in repo.select("floors")}
    groups = {g["id"]: g["name"] for g in repo.select("unit_groups")}
    tenants = {t["id"]: t["name"] for t in repo.select("tenants")}
    active = {}
    for contract in repo.select("contracts", {"status": "active"}):
        active.setdefault(contract["unit_id"], []).append(contract)
    inventory = InventoryService(repo)
    unit_counts = inventory.snapshot(all_units)
    total = sum(x["total"] for x in unit_counts.values())
    by_status = {key: sum(x[key] for x in unit_counts.values())
                 for key in ("vacant", "rented", "maintenance", "reserved")}
    occupied = by_status.get("rented", 0)
    vacant = by_status.get("vacant", 0)
    occupancy = occupied / total if total else 0
    occupancy_pct = round(occupancy * 100)
    content_width = max(320, (app.raw.width or 1200) - 248 - 64)
    metric_width = max(145, (content_width - 48) / 5)

    tone = {"primary": (c("primary"), c("ok_bg")), "info": (c("info"), c("info_bg")),
            "ok": (c("ok"), c("ok_bg")), "warn": (c("warn"), c("warn_bg"))}

    def metric(label, value, note, icon, kind):
        color, wash = tone[kind]
        return ft.Container(
            ft.Row([
                ft.Container(ft.Icon(icon, color=color, size=21), bgcolor=wash, border_radius=12, padding=11),
                ft.Column([kit.muted(label, 13), kit.text(value, 25, "bold"), kit.muted(note, 11)], spacing=2, expand=True),
                ft.Container(width=4, height=54, bgcolor=color, border_radius=4),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=c("card"), border=ft.border.all(1, c("line")), border_radius=16, padding=14, width=metric_width)

    summary = ft.Row([
        metric("إجمالي الوحدات", f"{total:,}", f"ضمن {len(all_units)} سجل", ft.Icons.APARTMENT, "primary"),
        metric("مؤجرة", f"{occupied:,}", f"{occupancy_pct}% من الإجمالي", ft.Icons.KEY, "info"),
        metric("شاغرة", f"{vacant:,}", "جاهزة للتأجير", ft.Icons.CHECK_CIRCLE_OUTLINE, "ok"),
        metric("صيانة", f"{by_status.get('maintenance', 0):,}", "تحتاج إلى متابعة", ft.Icons.HANDYMAN, "warn"),
        metric("محجوزة", f"{by_status.get('reserved', 0):,}", "عقود وحجوزات مستقبلية", ft.Icons.EVENT_AVAILABLE, "info"),
    ], spacing=12, wrap=True)

    occupancy_card = kit.card(ft.Column([
        ft.Row([kit.text("مؤشر الإشغال", 15, "bold"), kit.badge(f"{occupancy_pct}%", "info")],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        kit.progress(occupancy, c("primary")),
        ft.Row([kit.muted(f"{occupied:,} وحدة مؤجرة"), kit.muted(f"{vacant:,} وحدة شاغرة"),
                kit.muted(f"{by_status.get('reserved', 0):,} محجوزة")], spacing=18, wrap=True),
    ], spacing=10), padding=16)

    order = ["all", "rented", "vacant", "maintenance", "reserved"]
    labels = [f"الكل · {total}", f"مؤجرة · {occupied}", f"شاغرة · {vacant}",
              f"صيانة · {by_status.get('maintenance', 0)}", f"محجوزة · {by_status.get('reserved', 0)}"]

    def pick(i):
        st["status"] = order[i]
        app.refresh()

    q = kit.field("ابحث بالرمز أو المستأجر", st["q"], expand=True,
                  on_change=lambda e: st.update(q=e.control.value))
    q.on_submit = lambda e: app.refresh()
    rows = []
    visible_quantity = 0
    from ...i18n import matches
    for u in all_units:
        tenant_ids = {ct["tenant_id"] for ct in active.get(u["id"], [])}
        tenant_names = sorted({tenants.get(tid, "") for tid in tenant_ids if tenants.get(tid)})
        tenant_name = "، ".join(tenant_names[:2])
        if len(tenant_names) > 2:
            tenant_name += f" +{len(tenant_names) - 2}"
        counts = unit_counts[u["id"]]
        if st["status"] != "all" and counts[st["status"]] <= 0:
            continue
        if st["q"] and not matches(st["q"], u["code"], tenant_name):
            continue
        qty = int(u.get("quantity") or 1)
        visible_quantity += qty if st["status"] == "all" else counts[st["status"]]
        type_floor = " · ".join(x for x in (types.get(u["type_id"]), floors.get(u["floor_id"])) if x) or "—"
        state_items = []
        rented_numbers = sorted({number for contract in active.get(u["id"], [])
                                 if str(contract.get("start_date") or "")[:10] <= date.today().isoformat()
                                 for number in parse_unit_numbers(contract.get("unit_numbers"))})
        for state, label, kind in (("vacant", "شاغر", "ok"), ("rented", "مؤجر", "info"),
                                   ("maintenance", "صيانة", "warn"), ("reserved", "محجوز", "muted")):
            if counts[state]:
                amount = counts[state]
                if state == "rented" and rented_numbers:
                    serials = ",".join(map(str, rented_numbers[:5]))
                    if len(rented_numbers) > 5:
                        serials += f" +{len(rented_numbers) - 5}"
                    state_items.append(kit.badge(f"{label} #{serials}", kind))
                else:
                    state_items.append(kit.badge(f"{label} {amount}", kind))
        state_view = ft.Row(state_items, wrap=True, spacing=4, run_spacing=4)
        rows.append([
            kit.text(u["code"], 15, "bold"), type_floor,
            kit.badge(f"{qty} وحدة" if qty != 1 else "1", "info"),
            groups.get(u["group_id"], "—"), RENT_KIND.get(u["rent_kind"], u["rent_kind"]),
            kit.text(money(app, u["price"], u["currency_id"]), 14, "bold", color=c("primary")),
            state_view,
            tenant_name or "—",
        ])
    table = kit.table(["رمز الوحدة", "النوع · الطابق", "العدد", "الفئة", "التأجير", "السعر", "الحالة", "المستأجر"], rows,
                      empty="لا توجد وحدات مطابقة للفلاتر", on_row=lambda r: _unit_dialog(app, r[0].value),
                      col_widths=[1, 1.3, .8, 1, 1, 1.5, 1, 1.2], bordered=True)
    table_card = kit.section("سجل الوحدات", ft.Column([
        ft.Row([kit.muted(f"عرض {visible_quantity} من {total} وحدة · {len(rows)} سجل"), kit.muted("اضغط على أي صف للتعديل")],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
        table,
    ], spacing=10))
    return kit.page_body([
        kit.header("الوحدات", "صورة واضحة عن الإشغال والسعة والأسعار", [_unit_form_button(app)]),
        summary, occupancy_card,
        kit.tabs(labels, order.index(st["status"]), pick),
        ft.Row([q, kit.button("بحث", lambda e: app.refresh(), "secondary", ft.Icons.SEARCH)], spacing=10),
        table_card,
    ])

def _unit_form_button(app):
    return kit.button("إضافة وحدة", lambda e: _unit_dialog(app, None), "primary", ft.Icons.ADD)


def _unit_dialog(app, code):
    repo = app.repo
    u = (repo.select("units", {"code": code}, limit=1) or [None])[0] if code else None
    blds = [(b["id"], b["name"]) for b in repo.select("buildings")]
    if not blds:
        app.toast("أضف مجمعاً وبناية أولاً من الإعدادات", True); return
    f_code = kit.field("رمز الوحدة", u["code"] if u else "", expand=True)
    f_quantity = kit.field("العدد", u.get("quantity", 1) if u else "1", keyboard=ft.KeyboardType.NUMBER,
                           hint="مثال: 20", expand=True)
    f_b = kit.dropdown("البناية", blds, u["building_id"] if u else blds[0][0], expand=True)
    f_t = kit.dropdown("النوع", [(t["id"], t["name"]) for t in repo.select("unit_types")], u["type_id"] if u else None, expand=True)
    f_f = kit.dropdown("الطابق", [(t["id"], t["name"]) for t in repo.select("floors")], u["floor_id"] if u else None, expand=True)
    f_g = kit.dropdown("الفئة", [(g["id"], g["name"]) for g in repo.select("unit_groups")], u["group_id"] if u else None, expand=True)
    f_k = kit.dropdown("نوع التأجير", list(RENT_KIND.items()), u["rent_kind"] if u else "month", expand=True)
    f_p = kit.field("السعر", u["price"] if u else "", expand=True)

    def save(e):
        def work():
            quantity = int(f_quantity.value or 0)
            if quantity < 1:
                raise ValueError("العدد يجب أن يكون 1 أو أكثر")
            if u:
                counts = InventoryService(repo).snapshot([u])[u["id"]]
                allocated = sum(counts[k] for k in ("rented", "reserved", "maintenance"))
                if quantity < allocated:
                    raise ValueError(f"لا يمكن خفض العدد إلى {quantity}؛ يوجد {allocated} وحدة مؤجرة أو محجوزة أو تحت الصيانة")
            data = {"building_id": int(f_b.value), "code": f_code.value.strip(), "quantity": quantity,
                    "type_id": int(f_t.value) if f_t.value else None,
                    "floor_id": int(f_f.value) if f_f.value else None, "group_id": int(f_g.value) if f_g.value else None,
                    "rent_kind": f_k.value, "price": D(f_p.value or 0),
                    "currency_id": app.pref["id"]}
            if not data["code"]:
                raise ValueError("الرمز مطلوب")
            if u:
                repo.update("units", u["id"], data, u["version"])
            else:
                repo.insert("units", data)
            close_form(); app.refresh()
        guard(app, work)
    def close_form(e=None):
        if layer in app.raw.overlay:
            app.raw.overlay.remove(layer)
            app.raw.update()

    def form_section(title, content):
        return ft.Container(
            ft.Column([kit.text(title, 14, "bold"), content], spacing=10, tight=True),
            bgcolor=c("bg"), border=ft.border.all(1, c("line")), border_radius=12, padding=14)

    form = ft.Column([
        form_section("بيانات الوحدة", ft.Column([ft.Row([f_code, f_quantity], spacing=12),
                                                  kit.muted("تُرقّم الوحدات تلقائياً من 1 إلى العدد المسجل."), f_b], spacing=10, tight=True)),
        form_section("التصنيف والموقع", ft.Column([ft.Row([f_t, f_f], spacing=12), f_g], spacing=10, tight=True)),
        form_section("الإيجار والتسعير", ft.Row([f_k, f_p], spacing=12)),
    ], tight=True, spacing=12, scroll=ft.ScrollMode.AUTO, height=510)
    heading = ft.Row([
        ft.Column([kit.text("تعديل وحدة" if u else "إضافة وحدة", 20, "bold"),
                   kit.muted("أدخل بيانات الوحدة ثم احفظ التغييرات")], spacing=4, expand=True),
        ft.IconButton(ft.Icons.CLOSE, tooltip="إغلاق", on_click=close_form,
                      style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10), color=c("muted")))
    ], vertical_alignment=ft.CrossAxisAlignment.START)
    panel = ft.Container(
        content=ft.Column([heading, ft.Divider(height=1, color=c("line")), form,
                           ft.Row([kit.button("إلغاء", close_form, "secondary"), kit.button("حفظ", save)],
                                  alignment=ft.MainAxisAlignment.END, spacing=10)],
                          tight=True, spacing=14),
        width=560, padding=24, bgcolor=c("card"), border_radius=18,
        border=ft.border.all(1, c("border")),
        shadow=ft.BoxShadow(blur_radius=28, spread_radius=1, color="#33000000", offset=ft.Offset(0, 10)))
    layer = ft.Container(content=panel, expand=True, alignment=ft.alignment.center,
                          bgcolor="#66000000", padding=12)
    app.raw.overlay.append(layer)
    app.raw.update()




def tenants(app):
    st = app.state.setdefault("tenants", {"q": "", "sel": None})
    repo = app.repo
    all_t = repo.select("tenants", order="name")
    if not all_t:
        return kit.page_body([kit.header("المستأجرون", "", [kit.button("إضافة مستأجر", lambda e: _tenant_dialog(app, None), "primary", ft.Icons.ADD)]), empty_state(app)])
    all_contracts = repo.select("contracts", order="id desc")
    contracts_by_tenant, contracts_by_id = {}, {}
    for contract in all_contracts:
        contracts_by_tenant.setdefault(contract["tenant_id"], []).append(contract)
        contracts_by_id[contract["id"]] = contract
    units_ = {u["id"]: u for u in repo.select("units")}
    from ...i18n import matches
    q = kit.field("بحث بالاسم أو الهاتف أو الهوية", st["q"], expand=True, on_change=lambda e: st.update(q=e.control.value))
    q.on_submit = lambda e: app.refresh()
    rows = []
    for t in all_t:
        if st["q"] and not matches(st["q"], t["name"], t["phone"], t["national_id"]):
            continue
        current_contracts = [x for x in contracts_by_tenant.get(t["id"], []) if x["status"] == "active"]
        unit_labels = []
        for contract in current_contracts:
            unit = units_.get(contract["unit_id"], {})
            serials = ",".join(map(str, parse_unit_numbers(contract.get("unit_numbers"))))
            unit_labels.append(f"{unit.get('code', '—')}" + (f" #{serials}" if serials else f" ×{contract.get('unit_count', 1)}"))
        unit_summary = "، ".join(unit_labels[:3]) or "—"
        if len(unit_labels) > 3:
            unit_summary += f" +{len(unit_labels) - 3}"
        rows.append([kit.text(t["name"], 14, "bold"), t["phone"] or "—", unit_summary,
                     str(len(contracts_by_tenant.get(t["id"], []))), t["id"]])
    table = kit.table(["المستأجر", "الهاتف", "الوحدات وأرقامها", "العقود"], rows,
                      on_row=lambda r: (st.update(sel=r[4]), app.refresh()),
                      col_widths=[1.4, 1.1, 1.8, .6], bordered=True)
    sel_id = st.get("sel") or all_t[0]["id"]
    if not any(t["id"] == sel_id for t in all_t):
        sel_id = all_t[0]["id"]
        st["sel"] = sel_id
    sel = repo.get("tenants", sel_id)
    account = app.rep.tenant_financials(sel_id)
    tenant_contracts = account["contracts"]
    today = date.today().isoformat()
    preferred_id = app.pref["id"]

    def preferred_total(key):
        return sum((app.fin.convert_at(row[key], row["contract"]["currency_id"], preferred_id, today)
                    for row in tenant_contracts), Decimal(0))

    total_remaining = preferred_total("remaining")
    total_overdue = preferred_total("overdue")
    total_deposit_due = preferred_total("deposit_due")
    total_deposit_held = preferred_total("deposit_held")
    atts = repo.select("attachments", {"owner_type": "tenant", "owner_id": sel_id})

    def account_card(label, value, note, accent=None):
        return ft.Container(ft.Column([
            ft.Container(kit.muted(label, 12, max_lines=1, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS), height=18),
            ft.Container(ft.Text(str(value), size=17, weight=ft.FontWeight.BOLD, color=c("text"),
                                 max_lines=2, overflow=ft.TextOverflow.CLIP, text_align=ft.TextAlign.RIGHT),
                         height=44, alignment=ft.alignment.center_right),
            ft.Container(ft.Text(note, size=11, color=accent or c("muted"),
                                 max_lines=1, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS), height=16),
        ], spacing=4), width=155, height=112, padding=10, bgcolor=c("card"),
            border=ft.border.all(1, c("line")), border_radius=14, tooltip=str(value))

    profile = kit.section("البيانات الشخصية", ft.Column([
        ft.Row([kit.kv("الهاتف", sel["phone"] or "—"), kit.kv("رقم الهوية", sel["national_id"] or "—")], spacing=18),
        ft.Row([kit.kv("الكفيل", sel["guarantor"] or "—"), kit.kv("هاتف الكفيل", sel["guarantor_phone"] or "—")], spacing=18),
        kit.kv("العنوان", sel["address"] or "—"), kit.kv("ملاحظات", sel.get("note") or "—"),
        ft.Row([kit.muted(f"المرفقات: {len(atts)}"), *(kit.muted(a["filename"]) for a in atts[:4])], wrap=True, spacing=10),
    ], spacing=10))
    metrics = ft.Row([
        account_card("إجمالي المتبقي", money(app, total_remaining, preferred_id), "على جميع العقود", c("primary")),
        account_card("المتأخرات", money(app, total_overdue, preferred_id), "أقساط تجاوزت موعدها", c("danger")),
        account_card("تأمين غير مقبوض", money(app, total_deposit_due, preferred_id), "من التأمين المتفق", c("warn")),
        account_card("التأمين المحفوظ", money(app, total_deposit_held, preferred_id), "أمانات غير مستردة", c("info")),
    ], spacing=10, wrap=True)
    contract_cards = []
    for financial in tenant_contracts:
        contract = financial["contract"]
        unit = units_.get(contract["unit_id"], {})
        serials = ", ".join(map(str, parse_unit_numbers(contract.get("unit_numbers")))) or "—"
        contract_cards.append(kit.card(ft.Column([
            ft.Row([kit.text(contract["no"], 15, "bold"), status_badge(CONTRACT_STATUS, contract["status"])],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Row([kit.kv("الوحدة", unit.get("code", "—")), kit.kv("الأرقام", serials),
                    kit.kv("العدد", str(contract.get("unit_count", 1)))], spacing=18, wrap=True),
            ft.Row([kit.kv("بداية العقد", contract.get("start_date") or "—"),
                    kit.kv("نهاية العقد", contract.get("end_date") or "—"),
                    kit.kv("نوع التأجير", RENT_KIND.get(contract["rent_kind"], contract["rent_kind"]))], spacing=18, wrap=True),
            ft.Row([
                account_card("المجدول", money(app, financial["scheduled"], contract["currency_id"]), "إجمالي الأقساط"),
                account_card("المدفوع", money(app, financial["paid"], contract["currency_id"]), "مقبوض على العقد"),
                account_card("المتبقي", money(app, financial["remaining"], contract["currency_id"]), "على المستأجر", c("primary")),
                account_card("المتأخر", money(app, financial["overdue"], contract["currency_id"]), "مستحق سابق", c("danger")),
                account_card("تأمين غير مقبوض", money(app, financial["deposit_due"], contract["currency_id"]), "من المتفق", c("warn")),
                account_card("التأمين المحفوظ", money(app, financial["deposit_held"], contract["currency_id"]),
                             f"مقبوض {money(app, financial['deposit_received'], contract['currency_id'])} من {money(app, financial['deposit_expected'], contract['currency_id'])}", c("info")),
            ], spacing=8, wrap=True),
        ], spacing=12), padding=14))
    if not contract_cards:
        contract_cards = [kit.info_box("لا توجد عقود مسجلة لهذا المستأجر.", "info")]
    kind_names = {"receipt": "قبض إيجار", "deposit_in": "قبض تأمين", "deposit_refund": "إعادة تأمين",
                  "deposit_deduction": "استقطاع تأمين", "opening": "رصيد افتتاحي", "payment": "صرف"}
    voucher_rows = []
    for voucher in account["transactions"]:
        contract = contracts_by_id.get(voucher.get("contract_id"))
        voucher_rows.append([voucher.get("vdate") or "—", voucher.get("no") or "—",
                             kind_names.get(voucher["kind"], voucher["kind"]), contract["no"] if contract else "—",
                             money(app, voucher["amount"], voucher["currency_id"]),
                             status_badge({"approved": ("معتمد", "ok"), "pending": ("معلق", "warn"),
                                           "cancelled": ("ملغى", "muted")}, voucher["status"])])
    transactions = kit.table(["التاريخ", "رقم السند", "البيان", "العقد", "المبلغ", "الحالة"], voucher_rows,
                             empty="لا توجد حركة مالية مسجلة", col_widths=[1, 1, 1.5, 1, 1, .8], bordered=True)
    selected_header = kit.header(sel["name"], "ملف المستأجر والحسابات المرتبطة به", [
            kit.button("تعديل البيانات", lambda e: _tenant_dialog(app, sel), "secondary", ft.Icons.EDIT),
            kit.button("تذكير بالمتأخرات", lambda e: app.whatsapp_reminder(sel, total_overdue), "primary", ft.Icons.MESSAGE),
        ])
    detail_content = ft.Column([
        profile, metrics,
        kit.section(f"العقود والحسابات · {len(tenant_contracts)}", ft.Column(contract_cards, spacing=10)),
        kit.section("الحركة المالية", transactions),
    ], spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)
    detail_panel = ft.Column([selected_header, detail_content], spacing=10, expand=True)
    list_content = ft.Column([
        ft.Row([q, kit.button("بحث", lambda e: app.refresh(), "secondary", ft.Icons.SEARCH)], spacing=8),
        table, kit.muted("اختر مستأجراً لعرض ملفه المالي الكامل.")
    ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)
    list_panel = kit.card(ft.Column([kit.text(f"سجل المستأجرين · {len(all_t)}", 16, "bold"), list_content],
                                    spacing=10, expand=True), padding=14, expand=True)
    content_width = max(320, (app.raw.width or 1200) - 248 - 64)
    pane_height = max(360, (app.raw.height or 900) - 220)
    if content_width < 1000:
        content = ft.Column([
            ft.Container(list_panel, width=content_width, height=min(260, pane_height * .38)),
            ft.Container(detail_panel, width=content_width, height=pane_height),
        ], spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
    else:
        list_width = round(content_width * .34)
        content = ft.Row([ft.Container(list_panel, width=list_width, height=pane_height),
                          ft.Container(detail_panel, width=content_width - list_width - 16, height=pane_height)], spacing=16,
                         vertical_alignment=ft.CrossAxisAlignment.START)
    page_header = kit.header("المستأجرون", "سجل بيانات المستأجرين والعقود والذمم والتأمين",
                             [kit.button("إضافة مستأجر", lambda e: _tenant_dialog(app, None), "primary", ft.Icons.ADD)])
    return ft.Column([page_header, content], spacing=14, expand=True)


def _tenant_dialog(app, t):
    fs = {k: kit.field(lb, (t or {}).get(k) or "") for k, lb in (("name", "الاسم"), ("phone", "الهاتف"), ("national_id", "رقم الهوية"),
                                                                 ("guarantor", "الكفيل"), ("guarantor_phone", "هاتف الكفيل"), ("address", "العنوان"))}

    def save(e):
        def work():
            data = {k: f.value.strip() for k, f in fs.items()}
            if not data["name"]:
                raise ValueError("الاسم مطلوب")
            if t:
                app.repo.update("tenants", t["id"], data, t["version"])
            else:
                app.repo.insert("tenants", data)
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "تعديل مستأجر" if t else "إضافة مستأجر", ft.Container(ft.Column(list(fs.values()), tight=True, spacing=10), width=440),
                      [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", save)])


# ------------------------------------------------------------------ العقود والإخلاء
def contracts(app):
    st = app.state.setdefault("contracts", {"tab": 0})
    repo = app.repo
    app.cs.refresh_statuses()
    allc = repo.select("contracts", order="id desc")
    units_ = {u["id"]: u["code"] for u in repo.select("units")}
    ten = {t["id"]: t["name"] for t in repo.select("tenants")}
    soon = [x for x in allc if x["status"] == "active" and 0 <= days_left(x["end_date"] or "") <= 30]
    tabs_def = [("الكل", lambda x: True), ("ساري", lambda x: x["status"] == "active"), ("مسودة", lambda x: x["status"] == "draft"),
                ("ينتهي قريباً", lambda x: x in soon), ("منتهٍ أو مفسوخ", lambda x: x["status"] in ("ended", "terminated", "evacuated"))]
    labels = [f"{n} ({sum(1 for x in allc if f(x))})" for n, f in tabs_def]
    flt = tabs_def[st["tab"]][1]
    rows = []
    for x in allc:
        if not flt(x):
            continue
        acts = []
        if x["status"] == "draft":
            acts.append(ft.TextButton("اعتماد", on_click=lambda e, x=x: guard(app, lambda: (app.cs.activate(x["id"]), app.refresh()))))
        if x["status"] == "active":
            acts.append(ft.TextButton("تجديد", on_click=lambda e, x=x: _renew_dialog(app, x)))
            acts.append(ft.TextButton("إخلاء", on_click=lambda e, x=x: _evacuate_dialog(app, x)))
        if security.can(app.role, "contracts", "d"):
            acts.append(ft.TextButton("حذف", style=ft.ButtonStyle(color=c("danger")),
                                      on_click=lambda e, x=x: _delete_contract_dialog(app, x)))
        numbers = ", ".join(map(str, parse_unit_numbers(x.get("unit_numbers")))) or "—"
        rows.append([kit.text(x["no"], 14, "bold"), units_.get(x["unit_id"], "—"), numbers, str(x.get("unit_count", 1)), ten.get(x["tenant_id"], "—"), x["end_date"] or "—",
                     money(app, x["price"], x["currency_id"]), status_badge(CONTRACT_STATUS, x["status"]), ft.Row(acts, spacing=0)])
    table = kit.table(["رقم العقد", "مجموعة الوحدات", "الأرقام", "العدد", "المستأجر", "ينتهي", "الإيجار الإجمالي", "الحالة", "إجراء"], rows, "لا توجد عقود", col_widths=[1.2, 1, 1, .6, 1.5, 1.1, 1.3, 1, 1.6])
    return kit.page_body([kit.header("العقود", "إدارة العقود والتجديد والإخلاء وتصفية الحساب",
                                     [kit.button("عقد جديد", lambda e: app.go("contract_wizard"), "primary", ft.Icons.ADD)]),
                          kit.tabs(labels, st["tab"], lambda i: (st.update(tab=i), app.refresh())), kit.card(table)])


def _delete_contract_dialog(app, contract):
    dlg = None

    def confirm(e):
        def work():
            app.cs.delete(contract["id"], role=app.role)
            app.page.close(dlg)
            app.toast("تم حذف العقد وإطلاق أرقامه")
            app.refresh()
        guard(app, work)

    dlg = open_dialog(app, "حذف العقد", ft.Container(ft.Column([
        kit.text(f"هل تريد حذف العقد {contract['no']}؟", 16, "bold"),
        kit.info_box("سيُحذف العقد وأقساطه غير المدفوعة وتُتاح أرقام وحداته. لا يمكن حذف عقد له سندات قبض أو أقساط مدفوعة؛ استخدم الإخلاء في هذه الحالة.", "warn"),
    ], spacing=12), width=480), [
        kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"),
        kit.button("حذف العقد", confirm, "danger", ft.Icons.DELETE_OUTLINE),
    ])


def _renew_dialog(app, x):
    pct = kit.field("نسبة الزيادة %", "0"); qty = kit.field("المدة (عدد الفترات)", x["qty"])

    def go(e):
        def work():
            app.cs.renew(x["id"], qty=int(qty.value or x["qty"]), increase_pct=D(pct.value or 0), role=app.role)
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "تجديد العقد", ft.Container(ft.Column([kit.muted(f"العقد {x['no']}: يُنشأ عقد جديد مرتبط بالقديم."), pct, qty], tight=True, spacing=10), width=380),
                      [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("تجديد", go)])


def _evacuate_dialog(app, x):
    """تصفية الإخلاء: يُخصم من التأمين ما يستحق ويُعاد الباقي بسند صرف."""
    insts = app.repo.select("installments", {"contract_id": x["id"]})
    unpaid = sum((D(i["rent"]) + D(i["tax"]) + D(i["service"]) - D(i["paid"]) for i in insts if i["status"] not in ("paid", "cancelled") and i["due_date"] <= date.today().isoformat()), Decimal(0))
    deposit = D(x["deposit"])
    ded = kit.field("أضرار تُخصم من التأمين (المتأخرات تُخصم تلقائياً)", "0")
    refund = ft.Text("", size=20, weight=ft.FontWeight.BOLD, color=c("ok"))

    def upd(e=None):
        try:
            refund.value = money(app, max(Decimal(0), deposit - unpaid - D(ded.value or 0)), x["currency_id"]); refund.update()
        except Exception:
            pass
    ded.on_change = upd
    refund.value = money(app, max(Decimal(0), deposit - unpaid), x["currency_id"])

    def go(e):
        def work():
            r = app.cs.evacuate(x["id"], damages=D(ded.value or 0), user_id=app.uid, role=app.role)
            app.page.close(dlg)
            app.toast(f"تم الإخلاء. المُعاد: {money(app, r['refund'], x['currency_id'])}" + (f" · دين متبقٍ: {money(app, r['remaining_debt'], x['currency_id'])}" if r["remaining_debt"] else ""))
            app.refresh()
        guard(app, work)
    body = ft.Container(ft.Column([kit.muted(f"العقد {x['no']} · محضر الاستلام: حالة الوحدة والعدادات والصور."),
                                   kit.kv("التأمين المودع", money(app, deposit, x["currency_id"])), kit.kv("متأخرات مستحقة", money(app, unpaid, x["currency_id"])),
                                   ded, kit.muted("المبلغ المُعاد للمستأجر"), refund,
                                   kit.info_box("المستقطع من التأمين يتحول إلى إيراد. الصرف يتطلب موافقة المدير.", "warn")], tight=True, spacing=10), width=440)
    dlg = open_dialog(app, "تصفية الإخلاء", body, [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("اعتماد وإصدار براءة ذمة", go)])


# ------------------------------------------------------------------ تقويم الحجز
def calendar(app):
    st = app.state.setdefault("cal", {"start": (date.today() - timedelta(days=date.today().weekday())).isoformat()})
    start = datetime.strptime(st["start"], "%Y-%m-%d").date()
    days = [start + timedelta(days=i) for i in range(7)]
    repo = app.repo
    units_ = repo.select("units", order="code")
    ten = {t["id"]: t["name"] for t in repo.select("tenants")}
    head = ft.Row([ft.Container(kit.muted("الوحدة"), width=90)] + [ft.Container(kit.text(f"{DAYS[d.weekday()]} {d.day}", 13, "mid"), expand=1) for d in days], spacing=4)
    rows = [head, ft.Divider(height=1, color=c("line"))]
    for u in units_:
        bks = app.bk.week(u["id"], start.isoformat(), 7)
        cells = []
        for d in days:
            hit = [b for b in bks if b["start_dt"][:10] <= d.isoformat() <= b["end_dt"][:10]]
            if hit:
                tentative = any(b["status"] == "tentative" for b in hit)
                reserved = sum(int(b.get("unit_count") or 1) for b in hit)
                label = ten.get(hit[0]["tenant_id"], "حجز") if len(hit) == 1 else f"{len(hit)} حجوزات"
                cells.append(ft.Container(kit.text(f"{label} · {reserved}", 11, color=c("warn") if tentative else c("on_primary")),
                                          bgcolor=c("warn_bg") if tentative else c("primary"), border_radius=6, padding=4, expand=1, height=30,
                                          tooltip="مبدئي (بانتظار دفعة)" if tentative else "مؤكد"))
            else:
                cells.append(ft.Container(expand=1, height=30, bgcolor=c("chip"), border_radius=6))
        rows.append(ft.Row([ft.Container(kit.text(u["code"], 13, "bold"), width=90)] + cells, spacing=4))
    nav = [kit.button("الأسبوع السابق", lambda e: (st.update(start=(start - timedelta(days=7)).isoformat()), app.refresh()), "secondary"),
           kit.button("الأسبوع التالي", lambda e: (st.update(start=(start + timedelta(days=7)).isoformat()), app.refresh()), "secondary"),
           kit.button("حجز جديد", lambda e: _booking_dialog(app), "primary", ft.Icons.ADD)]
    sub = f"{days[0].day} - {days[-1].day} {MONTHS[days[-1].month - 1]} {days[-1].year} · النظام يمنع تداخل حجزين للوحدة نفسها"
    legend = ft.Row([kit.badge("مؤكد", "ok"), kit.badge("مبدئي (بانتظار دفعة)", "warn")], spacing=6)
    return kit.page_body([kit.header("تقويم الحجز", sub, nav), legend, kit.card(ft.Column(rows, spacing=4)) if units_ else empty_state(app)])


def _booking_dialog(app):
    all_units = app.repo.select("units")
    stock = InventoryService(app.repo).snapshot(all_units)
    units_ = [(u["id"], f"{u['code']} · متاح {stock[u['id']]['vacant']}") for u in all_units
              if u["rent_kind"] != "month" and stock[u["id"]]["vacant"] > 0]
    if not units_:
        app.toast("الحجز للوحدات اليومية/بالليلة/بالساعة فقط. غيّر نوع تأجير وحدة لتظهر هنا.", True); return
    ten = [(t["id"], t["name"]) for t in app.repo.select("tenants")]
    if not units_ or not ten:
        app.toast("أضف وحدة ومستأجراً أولاً", True); return
    fu = kit.dropdown("مجموعة الوحدات", units_, units_[0][0]); ft_ = kit.dropdown("المستأجر", ten, ten[0][0])
    count = kit.field("عدد الوحدات المحجوزة", "1", keyboard=ft.KeyboardType.NUMBER)
    fs = kit.field("من (YYYY-MM-DD)", date.today().isoformat()); fe = kit.field("إلى", (date.today() + timedelta(days=2)).isoformat())
    fd = kit.field("دفعة مقدمة", "0")

    def go(e):
        def work():
            app.bk.create(int(fu.value), int(ft_.value), fs.value, fe.value, deposit=D(fd.value or 0),
                          status="confirmed" if D(fd.value or 0) > 0 else "tentative", role=app.role,
                          unit_count=int(count.value or 0))
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "حجز جديد", ft.Container(ft.Column([fu, count, ft_, ft.Row([fs, fe]), fd], tight=True, spacing=10), width=440),
                      [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حجز", go)])
