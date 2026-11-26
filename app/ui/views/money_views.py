"""المالية والصندوق، السند، الرواتب، التقارير، الملاك، الصيانة."""
from __future__ import annotations
from datetime import date, timedelta
from decimal import Decimal
import flet as ft
from .. import kit
from ..tokens import c
from .common import *
from ...core.money import D, fmt, amount_in_words_ar
from ...core.inventory import InventoryService

VKIND = {"receipt": "قبض", "deposit_in": "تأمين", "opening": "افتتاحي", "payment": "صرف", "deposit_refund": "إرجاع تأمين",
         "deposit_deduction": "استقطاع تأمين"}
IN_KINDS = ("receipt", "deposit_in", "opening")


def finance(app):
    repo = app.repo
    today = date.today()
    per = repo.select("periods", [("pyear", "=", today.year), ("pmonth", "=", today.month)], limit=1)
    closed = bool(per and per[0]["status"] == "closed")
    bal = app.fin.balances()
    # Fixed card widths avoid flex expansion inside a wrapping Row. With
    # expand=True, Flet can allocate the entire viewport height to this row,
    # leaving a large gray surface instead of rendering the KPI contents.
    cards = [kit.kpi(f"رصيد {app.cur[k]['code']}", fmt(v, int(app.cur[k]["decimals"])) + " " + app.cur[k]["symbol"], "",
                     width=250) for k, v in bal.items()]
    cards.append(kit.kpi("الإجمالي بالعملة المفضلة", money(app, app.fin.total_preferred()), "", width=250))
    vs = repo.select("vouchers", order="id desc", limit=60)
    users = {u["id"]: u["full_name"] or u["username"] for u in repo.select("users")} if app.repo.supports_users else {}
    rows = []
    for v in vs:
        sign = "+" if v["kind"] in IN_KINDS else "−"
        col = c("ok") if sign == "+" else c("danger")
        st = {"approved": ("معتمد", "ok"), "pending": ("بانتظار الاعتماد", "warn"), "cancelled": ("ملغى", "muted")}.get(
            v["status"], (str(v["status"]), "muted"))
        rows.append([kit.text(v["no"], 14, "bold"), v["description"] or VKIND.get(v["kind"], ""), users.get(v["user_id"], "—"),
                     kit.text(f"{sign} {money(app, v['amount'], v['currency_id'])}", 14, "bold", color=col), kit.badge(*st[:1], st[1]),
                     ft.TextButton("عرض", on_click=lambda e, v=v: app.go("voucher", vid=v["id"]))])
    pend = [v for v in vs if v["status"] == "pending"]
    pend_ctl = []
    for v in pend:
        pend_ctl.append(ft.Row([ft.Column([kit.text(v["description"] or v["no"], 14), kit.muted(v["no"], 12)], spacing=0, expand=True),
                                kit.text(money(app, v["amount"], v["currency_id"]), 14, "bold"),
                                kit.button("اعتماد", lambda e, v=v: guard(app, lambda: (app.fin.approve(v["id"], app.uid, app.role), app.refresh())), "primary")]))
    cur_rates = [kit.kv(f"1 {k_['code']}", f"{fmt(k_['rate'], 0)} {app.pref['symbol']}") for k_ in app.cur.values() if k_["id"] != app.pref["id"]]
    right = ft.Column([kit.section(f"بانتظار الاعتماد ({len(pend)})", ft.Column(pend_ctl or [kit.muted("لا شيء")], spacing=10)),
                       kit.section("أسعار الصرف المعتمدة", ft.Column(cur_rates + [kit.muted("الحركات المفتوحة تُحتسب بالسعر الحالي. عند إغلاق الفترة تُجمَّد الأسعار.", 12)], spacing=8))], spacing=16)
    acts = [kit.button("جرد الصندوق", lambda e: _count_dialog(app), "secondary"),
            kit.button("إعادة فتح الفترة" if closed else "إغلاق الفترة", lambda e: _close_period(app, closed), "secondary"),
            kit.button("سند صرف", lambda e: _voucher_dialog(app, "payment"), "secondary"),
            kit.button("سند قبض", lambda e: _voucher_dialog(app, "receipt"), "primary")]
    # Separate the scrollable page from flex sizing. Expand children inside a
    # wrapping Row can receive unbounded constraints in Flet/Flutter and show
    # up as a blank gray surface on some window sizes.
    width = app.raw.width or 1200
    if width < 1050:
        lower = ft.Column([
            kit.section("حركات الصندوق", kit.table(["رقم السند", "البيان", "المستخدم", "المبلغ", "الحالة", ""],
                                                    rows, "لا حركات", col_widths=[1, 2, 1.2, 1.5, 1.2, .8])),
            right,
        ], spacing=16)
    else:
        lower = ft.Row([
            ft.Container(kit.section("حركات الصندوق", kit.table(["رقم السند", "البيان", "المستخدم", "المبلغ", "الحالة", ""],
                                                                  rows, "لا حركات", col_widths=[1, 2, 1.5, 1.5, 1.2, .8])),
                         expand=3),
            ft.Container(right, expand=2),
        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START)
    return kit.page_body([
        kit.header("المالية والصندوق", f"الفترة: {MONTHS[today.month - 1]} {today.year} · " + ("مغلقة" if closed else "مفتوحة"), acts),
        ft.Row(cards, spacing=12, wrap=True, run_spacing=12),
        lower,
    ])


def _close_period(app, closed):
    def work():
        t = date.today()
        if closed:
            app.fin.reopen_period(t.year, t.month, app.role)
        else:
            app.fin.close_period(t.year, t.month, app.uid, app.role)
        app.refresh()
    guard(app, work)


def _count_dialog(app):
    cur = kit.dropdown("العملة", [(k, v["code"]) for k, v in app.cur.items()], app.pref["id"])
    actual = kit.field("المبلغ الفعلي في الصندوق", "")
    out = ft.Text("", size=14)

    def go(e):
        def work():
            r = app.fin.cash_count(int(cur.value), D(actual.value or 0), app.uid)
            out.value = f"الدفتري: {fmt(r['book'])} · الفرق: {fmt(r['diff'])}"; out.update()
        guard(app, work)
    dlg = open_dialog(app, "جرد الصندوق", ft.Container(ft.Column([cur, actual, out], tight=True, spacing=10), width=380),
                      [kit.button("إغلاق", lambda e: app.page.close(dlg), "secondary"), kit.button("تسجيل الجرد", go)])


def _voucher_dialog(app, kind, installment=None):
    cur = kit.dropdown("العملة", [(k, v["code"]) for k, v in app.cur.items()], app.pref["id"])
    amount = kit.field("المبلغ", "", keyboard=ft.KeyboardType.NUMBER)
    desc = kit.field("البيان", "")
    extras = []
    if kind == "receipt":
        opts = []
        for o in app.rep.overdue():
            t = app.repo.get("tenants", o["tenant_id"])
            opts.append((o["installment_id"], f"{o['contract_no']} · {t['name']} · {o['due_date']} · {fmt(o['owed'])}"))
        inst = kit.dropdown("القسط (اختياري)", opts, installment, expand=True)
        extras.append(inst)
    else:
        cats = [(x["id"], x["name"]) for x in app.repo.select("expense_categories")]
        catd = kit.dropdown("البند", cats, cats[0][0] if cats else None); extras.append(catd)

    def go(e):
        def work():
            if kind == "receipt":
                r = app.fin.receive(D(amount.value or 0), int(cur.value), app.uid, installment_id=int(extras[0].value) if extras[0].value else None,
                                    description=desc.value, role=app.role)
            else:
                r = app.fin.pay(D(amount.value or 0), int(cur.value), app.uid, category_id=int(extras[0].value) if extras[0].value else None,
                                description=desc.value, role=app.role)
            app.page.close(dlg); app.toast(f"تم إصدار السند {r['no']}" + (" (بانتظار الاعتماد)" if r.get("status") == "pending" else ""))
            app.go("voucher", vid=r["id"]) if kind == "receipt" else app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "سند قبض" if kind == "receipt" else "سند صرف", ft.Container(ft.Column(extras + [ft.Row([amount, cur]), desc], tight=True, spacing=10), width=480),
                      [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("إصدار", go)])


def voucher(app, vid=None, **_):
    v = app.repo.get("vouchers", vid) if vid else (app.repo.select("vouchers", order="id desc", limit=1) or [None])[0]
    if not v:
        return kit.page_body([kit.header("السند"), kit.muted("لا توجد سندات")])
    cur = app.cur[v["currency_id"]]
    ten = app.repo.get("tenants", v["tenant_id"]) if v["tenant_id"] else None
    company = (app.repo.select("settings", {"k": "company_name"}, limit=1) or [{"v": ""}])[0]["v"] or "[اسم الشركة]"
    words = amount_in_words_ar(int(D(v["amount"])))
    title = {"receipt": "سند قبض", "payment": "سند صرف"}.get(v["kind"], "سند " + VKIND.get(v["kind"], ""))
    from ...core.reports import ReportService  # noqa
    paper = ft.Container(ft.Column([
        ft.Row([ft.Container(kit.text((company or "ش")[0], 20, "bold", color=c("side")), width=44, height=44, bgcolor=c("accent"), border_radius=10, alignment=ft.alignment.center),
                ft.Column([kit.text(company, 18, "bold"), kit.muted("سند رسمي")], spacing=0)], spacing=12),
        ft.Divider(color=c("line")),
        ft.Row([kit.text(title, 22, "bold"), kit.text(f"رقم: {v['no']}", 14)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        kit.muted(f"التاريخ: {v['vdate']}"),
        kit.kv("المستأجر", ten["name"] if ten else "—"), kit.kv("البيان", v["description"] or "—"),
        kit.kv("الحالة", {"approved": "معتمد", "pending": "بانتظار الاعتماد", "cancelled": "ملغى"}[v["status"]]),
        ft.Container(ft.Column([kit.muted("المبلغ" + (" المقبوض" if v["kind"] in IN_KINDS else " المصروف")),
                                kit.text(f"{fmt(v['amount'], int(cur['decimals']))} {cur['symbol']}", 28, "bold", color=c("primary")),
                                kit.muted(f"فقط {words} {cur['name']} لا غير." if cur["code"] == "IQD" else "")], spacing=4),
                     bgcolor=c("ok_bg"), border_radius=12, padding=16),
        ft.Row([kit.muted("توقيع المستلم: ____________"), kit.muted(f"المستخدم: {app.user.get('full_name') or app.user.get('username', '')}")],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN)], spacing=12),
        bgcolor="#FFFFFF", border_radius=12, padding=24, width=520, border=ft.border.all(1, c("line")))
    acts = [kit.button("طباعة", lambda e: app.print_voucher(v), "primary"), kit.button("حفظ PDF", lambda e: app.save_voucher_pdf(v), "secondary"),
            kit.button("مشاركة عبر واتساب", lambda e: app.whatsapp_voucher(v, ten), "secondary")]
    if v["status"] != "cancelled":
        acts.append(kit.button("إلغاء السند", lambda e: _cancel_dialog(app, v), "danger"))
    return kit.page_body([kit.header(f"{title} {v['no']}", "جاهز للطباعة والمشاركة من كل الأجهزة", acts), ft.Row([paper], alignment=ft.MainAxisAlignment.CENTER)])


def _cancel_dialog(app, v):
    r = kit.field("سبب الإلغاء (إلزامي)", "")

    def go(e):
        def work():
            app.fin.cancel(v["id"], r.value, app.uid, app.role); app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "إلغاء السند", ft.Container(ft.Column([kit.muted("السند لا يُحذف بل يُلغى ويبقى في السجل."), r], tight=True), width=380),
                      [kit.button("رجوع", lambda e: app.page.close(dlg), "secondary"), kit.button("إلغاء السند", go, "danger")])


# ------------------------------------------------------------------ الرواتب
PAY_LABEL = {"monthly_fixed": "شهري ثابت", "monthly_variable": "شهري غير ثابت", "daily": "يومي", "hourly": "بالساعة"}


def payroll(app):
    repo = app.repo
    month = date.today().strftime("%Y-%m")
    lines = repo.select("payroll_lines", {"pay_month": month})
    emps = {e["id"]: e for e in repo.select("employees")}
    rows = [[kit.text(emps[l["employee_id"]]["name"], 14, "bold"), emps[l["employee_id"]]["job"] or "—", PAY_LABEL.get(emps[l["employee_id"]]["pay_kind"]),
             money(app, l["base"], emps[l["employee_id"]]["currency_id"]), str(l["qty"]), fmt(l["bonus"]), fmt(l["deduction"]),
             kit.text(money(app, l["net"], emps[l["employee_id"]]["currency_id"]), 14, "bold"),
             kit.badge("مدفوع" if l["status"] == "paid" else "مسودة", "ok" if l["status"] == "paid" else "muted")] for l in lines]
    total = sum((D(l["net"]) for l in lines), Decimal(0))
    kp = ft.Row([kit.kpi("عدد الموظفين", str(len(emps))), kit.kpi("إجمالي الصافي", money(app, total)), kit.kpi("الحالة", "مدفوع" if lines and all(l["status"] == "paid" for l in lines) else "مسودة")], spacing=12)
    acts = [kit.button("إضافة موظف", lambda e: _emp_dialog(app), "secondary"),
            kit.button("إعداد كشف الشهر", lambda e: guard(app, lambda: (app.pr.prepare(month, role=app.role), app.refresh())), "secondary"),
            kit.button("اعتماد الكشف وصرف الرواتب", lambda e: guard(app, lambda: (app.pr.approve_run(month, app.uid, app.role), app.refresh())), "primary")]
    return kit.page_body([kit.header("الرواتب والأجور", f"كشف شهر {MONTHS[date.today().month - 1]} {date.today().year}", acts), kp,
                          kit.card(kit.table(["الموظف", "الوظيفة", "نوع الأجر", "الأساس", "الكمية", "مكافآت", "خصومات وسلف", "الصافي", "الحالة"], rows, "اضغط «إعداد كشف الشهر»", col_widths=[1.3, 1, 1, 1.2, .6, .8, 1, 1.3, .9])),
                          kit.info_box("أنواع الأجر: شهري ثابت، شهري غير ثابت (يُدخل المبلغ كل شهر)، يومي (أيام العمل × الأجر)، بالساعة (الساعات × الأجر). عند اعتماد الكشف يُصدر سند صرف لكل موظف.")])


def _emp_dialog(app):
    n = kit.field("الاسم", ""); j = kit.field("الوظيفة", ""); k = kit.dropdown("نوع الأجر", list(PAY_LABEL.items()), "monthly_fixed"); b = kit.field("الأجر الأساسي", "")

    def go(e):
        def work():
            app.repo.insert("employees", {"name": n.value, "job": j.value, "pay_kind": k.value, "base_amount": D(b.value or 0), "currency_id": app.pref["id"]})
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "إضافة موظف", ft.Container(ft.Column([n, j, k, b], tight=True, spacing=10), width=380), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


# ------------------------------------------------------------------ التقارير
def reports(app, tenant=None, **_):
    st = app.state.setdefault("rep", {"tab": 0})
    names = ["الأرباح والخسائر", "المتأخرات", "الإشغال", "العقود المنتهية", "كشف حساب مستأجر"]
    if tenant:
        st["tab"] = 4; st["tenant"] = tenant
    today = date.today()
    s, e_ = today.replace(day=1).isoformat(), today.isoformat()
    if st["tab"] == 0:
        pl = app.rep.profit_loss(s, e_)
        rows = [[kit.text("الإيرادات", 14, "bold"), fmt(pl["income"])]] + [[k, "- " + fmt(v)] for k, v in pl["expenses_by_category"].items()] + \
               [[kit.text("إجمالي المصروفات", 14, "bold"), "- " + fmt(pl["expenses"])], [kit.text("صافي الربح", 15, "bold", color=c("ok")), kit.text(fmt(pl["net"]), 15, "bold", color=c("ok"))]]
        body = ft.Column([kit.muted(f"الفترة: {MONTHS[today.month - 1]} {today.year} · الفترة مفتوحة، فالمبالغ تُحتسب بسعر الصرف الحالي."), kit.table(["البند", pl["currency"]], rows)], spacing=10)
    elif st["tab"] == 1:
        tn = {t["id"]: t["name"] for t in app.repo.select("tenants")}
        body = kit.table(["العقد", "المستأجر", "الاستحقاق", "أيام التأخير", "المتبقي"], [[o["contract_no"], tn.get(o["tenant_id"]), o["due_date"], str(o["days_late"]), money(app, o["owed"], o["currency_id"])] for o in app.rep.overdue()], "لا متأخرات")
    elif st["tab"] == 2:
        o = app.rep.occupancy()
        body = ft.Row([kit.kpi("الكل", str(o["total"]), width=150), kit.kpi("مؤجرة", str(o["rented"]), width=150),
                       kit.kpi("شاغرة", str(o["vacant"]), width=150), kit.kpi("محجوزة", str(o["reserved"]), width=150),
                       kit.kpi("صيانة", str(o["maintenance"]), width=150), kit.kpi("نسبة الإشغال", f"{o['pct']}%", width=150)],
                      spacing=12, wrap=True)
    elif st["tab"] == 3:
        un = {u["id"]: u["code"] for u in app.repo.select("units")}
        body = kit.table(["العقد", "الوحدة", "ينتهي", "المتبقي"], [[x["no"], un.get(x["unit_id"]), x["end_date"], f"{x['days_left']} يوم"] for x in app.rep.expiring_contracts(60)], "لا عقود")
    else:
        tens = [(t["id"], t["name"]) for t in app.repo.select("tenants")]
        pick = kit.dropdown("المستأجر", tens, st.get("tenant"), lambda e: (st.update(tenant=int(e.control.value)), app.refresh()), width=300)
        rows = [[x["date"], x["no"], VKIND.get(x["kind"], x["kind"]), money(app, x["amount"], x["currency_id"]), x["description"] or "—"] for x in (app.rep.tenant_statement(int(st["tenant"])) if st.get("tenant") else [])]
        body = ft.Column([pick, kit.table(["التاريخ", "السند", "النوع", "المبلغ", "البيان"], rows, "اختر مستأجراً")], spacing=10)
    acts = [kit.button("تصدير Excel", lambda e: app.export_excel(names[st["tab"]]), "secondary"), kit.button("طباعة", lambda e: app.toast("اختر طابعتك من نافذة النظام"), "secondary")]
    return kit.page_body([kit.header("التقارير", "تقارير مالية وتشغيلية قابلة للتصدير", acts), kit.tabs(names, st["tab"], lambda i: (st.update(tab=i), app.refresh())), kit.card(body)])


# ------------------------------------------------------------------ الملاك
def owners(app):
    repo = app.repo
    mode_row = repo.select("settings", {"k": "owners_mode"})
    mode = mode_row[0] if mode_row else {"id": None, "v": "single", "version": 0}
    today = date.today()
    all_owners = repo.select("owners")
    active_owners = [o for o in all_owners if o.get("active", True)]
    total_shares = sum((D(o.get("share_pct") or 0) for o in active_owners), Decimal(0))
    shares_valid = (mode["v"] == "single" or len(active_owners) <= 1 or abs(total_shares - 100) < 0.001)

    d = None
    if shares_valid:
        try:
            d = app.rep.distribute_profit(today.replace(day=1).isoformat(), today.isoformat())
        except Exception:
            d = None

    def set_mode(i):
        m = "single" if i == 0 else "multi"
        if mode["id"]:
            repo.update("settings", mode["id"], {"v": m}, mode["version"])
        else:
            repo.insert("settings", {"k": "owners_mode", "v": m})
        app.refresh()

    tabs = kit.tabs(["مالك واحد", "ملاك متعددون بحصص"], 0 if mode["v"] == "single" else 1, set_mode)
    note = ("كل صافي الأرباح يعود للمالك مباشرة ولا توجد حصص. عمولة الإدارة اختيارية وتُفعَّل من الإعدادات."
            if mode["v"] == "single" else
            "مجموع الحصص يجب أن يساوي 100%. لكل مالك كشف حساب خاص وسندات سحب.")

    width = app.raw.width or 1200
    kpi_width = max(180, min(250, (width - 250 - 48) / 4))

    net_val = d["net"] if d else Decimal(0)
    comm_val = d["commission"] if d else Decimal(0)
    dist_val = d["distributable"] if d else Decimal(0)

    kpis = ft.Row([
        kit.kpi("صافي أرباح الشهر", money(app, net_val), f"فترة: {MONTHS[today.month - 1]} {today.year}", width=kpi_width),
        kit.kpi("عمولة الإدارة", money(app, comm_val), "تُستقطع قبل التوزيع", note_color=c("info"), width=kpi_width),
        kit.kpi("القابل للتوزيع", money(app, dist_val), "حصة الملاك الإجمالية", note_color=c("ok"), width=kpi_width),
        kit.kpi("عدد الملاك", f"{len(active_owners)} مالك نشط", f"إجمالي الحصص: {total_shares}%", width=kpi_width),
    ], spacing=12, wrap=True, run_spacing=12)

    status_box = None
    if not shares_valid:
        status_box = kit.info_box(f"تنبيه: مجموع حصص الملاك الحالي {total_shares}% ولا يساوي 100%. يرجى تعديل الحصص في الجدول أدناه لتفعيل التوزيع الدقيق للأرباح.", "danger")
    elif mode["v"] == "multi":
        status_box = kit.info_box("حصص الملاك مكتملة (100%). يتم احتساب الأرباح والسحوبات وفقاً للنسب المحددة لكل مالك.", "ok")

    owners_table_card = _owners_management_card(app, all_owners, mode["v"] == "multi")

    if not shares_valid or d is None:
        return kit.page_body([
            kit.header("الملاك وتوزيع الأرباح", "إدارة حسابات الملاك وتوزيع صافي الأرباح الدورية",
                       [kit.button("إضافة مالك جديد", lambda e: _owner_dialog(app), "primary", ft.Icons.PERSON_ADD)]),
            tabs,
            status_box or kit.info_box(note),
            kpis,
            owners_table_card
        ])

    rows = []
    for s in d["shares"]:
        name = s.get("name") or (repo.get("owners", s["owner_id"]) or {"name": "—"})["name"]
        rem = s.get("remaining", s["amount"])
        rows.append([
            name,
            f"{s['pct']}%",
            fmt(s["amount"]),
            fmt(s.get("draws", 0)),
            kit.text(fmt(rem), 14, "bold", color=c("ok") if rem >= 0 else c("danger")),
        ])

    dist_card = kit.section(
        f"توزيع صافي أرباح شهر {MONTHS[today.month - 1]} {today.year}",
        kit.table(["المالك", "الحصة %", "نصيبه من الأرباح", "إجمالي السحوبات", "المتبقي له"], rows, col_widths=[1.5, 1, 1.3, 1.3, 1.3])
    )

    summary_card = kit.card(ft.Column([
        ft.Row([
            ft.Icon(ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, size=20, color=c("primary")),
            kit.text("ملخص الحسبة المالية", 16, "bold")
        ], spacing=8),
        ft.Divider(height=1, color=c("line")),
        kit.kv("صافي أرباح الفترة", money(app, d["net"])),
        kit.kv("عمولة الإدارة", "- " + money(app, d["commission"])),
        ft.Divider(height=1, color=c("line")),
        kit.kv("المبلغ الصافي للتوزيع", money(app, d["distributable"]), bold=True),
        kit.kv("نسبة التوزيع الإجمالية", "100%"),
        kit.muted("تُحسب السحوبات من سندات الصرف المرتبطة بحساب كل مالك.", 12)
    ], spacing=10), padding=18)

    if width < 1050:
        main_layout = ft.Column([
            ft.Container(dist_card),
            summary_card,
            owners_table_card
        ], spacing=16)
    else:
        main_layout = ft.Column([
            ft.Row([
                ft.Container(dist_card, expand=3),
                ft.Container(summary_card, expand=2)
            ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
            owners_table_card
        ], spacing=16)

    return kit.page_body([
        kit.header("الملاك وتوزيع الأرباح", "إدارة حسابات الملاك وتوزيع صافي الأرباح الدورية",
                   [kit.button("إضافة مالك جديد", lambda e: _owner_dialog(app), "primary", ft.Icons.PERSON_ADD)]),
        tabs,
        status_box or kit.info_box(note),
        kpis,
        main_layout
    ])


def _owners_management_card(app, owners_list, is_multi):
    rows = []
    for o in owners_list:
        actions = ft.Row([
            ft.IconButton(ft.Icons.EDIT_OUTLINED, icon_size=18, tooltip="تعديل",
                          on_click=lambda e, o=o: _owner_dialog(app, o)),
            ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18, icon_color=c("danger"), tooltip="حذف",
                          on_click=lambda e, o=o: _delete_owner_dialog(app, o))
        ], spacing=4)
        active_badge = kit.badge("نشط", "ok") if o.get("active", True) else kit.badge("غير نشط", "muted")
        rows.append([
            o["name"],
            f"{o.get('share_pct', 0)}%",
            o.get("phone") or "—",
            active_badge,
            actions
        ])
    return kit.section(
        "سجل الملاك والحصص",
        kit.table(["اسم المالك", "نسبة الحصة %", "رقم الهاتف", "الحالة", "إجراءات"],
                  rows, "لا يوجد ملاك مسجلون بعد", col_widths=[1.5, 1, 1.2, 1, 1]),
        action=kit.button("إضافة مالك", lambda e: _owner_dialog(app), "secondary", ft.Icons.ADD)
    )


def _owner_dialog(app, owner=None):
    is_edit = owner is not None
    n = kit.field("اسم المالك", owner["name"] if is_edit else "")
    s = kit.field("نسبة الحصة %", str(owner["share_pct"]) if is_edit else "100", keyboard=ft.KeyboardType.NUMBER)
    p = kit.field("رقم الهاتف", owner.get("phone") or "" if is_edit else "")

    def go(e):
        def work():
            name_val = n.value.strip()
            if not name_val:
                raise ValueError("يرجى إدخال اسم المالك")
            share_val = D(s.value or 0)
            if share_val < 0 or share_val > 100:
                raise ValueError("نسبة الحصة يجب أن تكون بين 0 و 100%")
            if is_edit:
                app.repo.update("owners", owner["id"], {"name": name_val, "share_pct": share_val, "phone": p.value.strip()}, owner["version"])
            else:
                app.repo.insert("owners", {"name": name_val, "share_pct": share_val, "phone": p.value.strip(), "active": True})
            app.page.close(dlg)
            app.refresh()
        guard(app, work)

    title = "تعديل بيانات مالك" if is_edit else "إضافة مالك جديد"
    dlg = open_dialog(app, title, ft.Container(ft.Column([n, s, p], tight=True, spacing=12), width=380),
                      [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


def _delete_owner_dialog(app, owner):
    def go(e):
        def work():
            draws = app.repo.select("owner_draws", {"owner_id": owner["id"]})
            if draws:
                raise ValueError("لا يمكن حذف المالك لوجود سحوبات مسجلة باسمه؛ يمكنك تعديل حصته أو تعطيله.")
            app.repo.delete("owners", owner["id"], owner["version"])
            app.page.close(dlg)
            app.refresh()
        guard(app, work)

    dlg = open_dialog(app, "حذف المالك",
                      ft.Column([kit.text(f"هل أنت متأكد من حذف المالك '{owner['name']}'؟", 14),
                                 kit.muted("سيتم حذف سجل المالك نهائياً.")], tight=True, spacing=10),
                      [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"),
                       kit.button("تأكيد الحذف", go, "danger")])


# ------------------------------------------------------------------ الصيانة
def maintenance(app):
    repo = app.repo
    items = repo.select("maintenance", order="id desc")
    un = {u["id"]: u["code"] for u in repo.select("units")}
    width = app.raw.width or 1200

    total_count = len(items)
    open_count = len([m for m in items if m.get("status") in ("open", "new")])
    in_prog_count = len([m for m in items if m.get("status") == "in_progress"])
    done_count = len([m for m in items if m.get("status") == "done"])
    total_cost = sum((D(m.get("cost") or 0) for m in items), Decimal(0))
    kpi_w = max(170, min(240, (width - 250 - 48) / 4))

    kpis = ft.Row([
        kit.kpi("إجمالي الطلبات", str(total_count), "كل طلبات الصيانة", width=kpi_w),
        kit.kpi("جديدة بانتظار البدء", str(open_count), "تحتاج إلى إسناد وفحص", note_color=c("warn"), width=kpi_w),
        kit.kpi("قيد التنفيذ", str(in_prog_count), "أعمال جارية حالياً", note_color=c("info"), width=kpi_w),
        kit.kpi("منجزة ومقفلة", str(done_count), "أعمال مكتملة", note_color=c("ok"), width=kpi_w),
        kit.kpi("إجمالي التكاليف", money(app, total_cost), "", width=kpi_w),
    ], spacing=12, wrap=True, run_spacing=12)

    cols = [
        ("open", "طلبات جديدة", ft.Icons.SCHEDULE, "warn"),
        ("in_progress", "قيد التنفيذ", ft.Icons.HANDYMAN_OUTLINED, "info"),
        ("done", "منجزة ومقفلة", ft.Icons.CHECK_CIRCLE_OUTLINE, "ok"),
    ]

    columns = []
    for key, title, icon, color_key in cols:
        cs = [m for m in items if (m.get("status") == key or (key == "open" and m.get("status") == "new"))]
        cards = []
        for m in cs:
            cards.append(_maint_card(app, m, un, key))

        col_header = ft.Container(
            ft.Row([
                ft.Row([
                    ft.Icon(icon, size=18, color=c(color_key)),
                    kit.text(title, 15, "bold")
                ], spacing=8),
                kit.badge(str(len(cs)), color_key)
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            padding=ft.padding.symmetric(horizontal=4, vertical=6),
            border=ft.border.only(bottom=ft.BorderSide(2, c(color_key)))
        )

        content = ft.Column(cards, spacing=12) if cards else ft.Container(
            ft.Column([
                ft.Icon(ft.Icons.CHECK_BOX_OUTLINE_BLANK, size=30, color=c("muted")),
                kit.muted(f"لا توجد طلبات {title}", 13)
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6),
            alignment=ft.alignment.center,
            padding=32,
            border=ft.border.all(1, c("line")),
            border_radius=10,
            bgcolor=c("card")
        )

        col_box = ft.Container(
            ft.Column([col_header, content], spacing=12),
            bgcolor=c("card"),
            border=kit._border(),
            border_radius=14,
            padding=14,
            expand=1 if width >= 900 else False
        )
        columns.append(col_box)

    if width < 900:
        board = ft.Column(columns, spacing=16)
    else:
        board = ft.Row(columns, spacing=16, vertical_alignment=ft.CrossAxisAlignment.START)

    return kit.page_body([
        kit.header("الصيانة والتشغيل", "متابعة طلبات الصيانة وتكاليفها وحالة الإنجاز",
                   [kit.button("طلب صيانة جديد", lambda e: _maint_dialog(app), "primary", ft.Icons.ADD_TASK)]),
        kpis,
        board,
        kit.info_box("عند إنجاز طلب الصيانة وإقفاله تُسجَّل التكلفة تلقائياً كمصروف مرتبط بالوحدة، ويمكن استقطاعها من تأمين المستأجر في حال كان المتسبب في العطل.", "info")
    ])


def _maint_card(app, m, un, key):
    pr = PRIORITY.get(m.get("priority"), ("عادية", "info"))
    nxt = {"open": "in_progress", "in_progress": "done"}.get(key)
    nxt_label = "بدء التنفيذ" if key == "open" else ("إنجاز وإقفال" if key == "in_progress" else None)
    nxt_icon = ft.Icons.PLAY_ARROW_ROUNDED if key == "open" else ft.Icons.DONE_ALL

    details = [
        ft.Row([
            ft.Icon(ft.Icons.APARTMENT, size=15, color=c("muted")),
            kit.text(f"الوحدة: {un.get(m.get('unit_id'), '—')}", 13, "mid")
        ], spacing=6),
        ft.Row([
            ft.Icon(ft.Icons.ENGINEERING_OUTLINED, size=15, color=c("muted")),
            kit.muted(f"الفني: {m.get('tech_name') or 'غير محدد'}", 13)
        ], spacing=6),
        ft.Row([
            ft.Icon(ft.Icons.PAYMENTS_OUTLINED, size=15, color=c("ok")),
            kit.text(money(app, m.get("cost", 0), m.get("currency_id")), 13, "bold", color=c("ok"))
        ], spacing=6),
    ]

    if m.get("unit_count", 0):
        details.append(
            ft.Container(
                ft.Row([
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=14, color=c("danger")),
                    kit.text(f"وحدات متوقفة: {m['unit_count']}", 12, "bold", color=c("danger"))
                ], spacing=4),
                bgcolor=c("danger_bg"), padding=ft.padding.symmetric(horizontal=8, vertical=3), border_radius=6
            )
        )

    if m.get("opened"):
        details.append(
            ft.Row([
                ft.Icon(ft.Icons.CALENDAR_TODAY_OUTLINED, size=13, color=c("muted")),
                kit.muted(f"تاريخ الفتح: {str(m['opened'])[:10]}", 11)
            ], spacing=6)
        )

    if key == "done" and m.get("closed"):
        details.append(
            ft.Row([
                ft.Icon(ft.Icons.EVENT_AVAILABLE_OUTLINED, size=13, color=c("ok")),
                kit.text(f"تاريخ الإنجاز: {str(m['closed'])[:10]}", 11, color=c("ok"))
            ], spacing=6)
        )

    actions = []
    if nxt and nxt_label:
        btn_style = ft.ButtonStyle(
            bgcolor=c("primary") if key == "open" else c("ok"),
            color=c("on_primary"),
            shape=ft.RoundedRectangleBorder(radius=8),
            padding=ft.padding.symmetric(horizontal=12, vertical=8)
        )
        actions.append(
            ft.FilledButton(
                nxt_label,
                icon=nxt_icon,
                on_click=lambda e, m=m, nxt=nxt: _advance(app, m, nxt),
                style=btn_style
            )
        )

    actions.append(
        ft.IconButton(
            ft.Icons.DELETE_OUTLINE,
            icon_color=c("danger"),
            icon_size=18,
            tooltip="حذف الطلب",
            on_click=lambda e, m=m: _delete_maint_dialog(app, m)
        )
    )

    return ft.Container(
        ft.Column([
            ft.Row([
                kit.text(m.get("title") or "طلب صيانة", 14, "bold", expand=True),
                kit.badge(pr[0], pr[1])
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Divider(height=1, color=c("line")),
            ft.Column(details, spacing=6),
            ft.Row(actions, alignment=ft.MainAxisAlignment.END, spacing=6)
        ], spacing=8),
        bgcolor=c("bg"),
        border=kit._border(),
        border_radius=12,
        padding=12
    )


def _delete_maint_dialog(app, m):
    def go(e):
        def work():
            app.repo.delete("maintenance", m["id"], m["version"])
            app.page.close(dlg)
            app.refresh()
        guard(app, work)

    dlg = open_dialog(
        app,
        "حذف طلب صيانة",
        ft.Column([
            kit.text(f"هل أنت متأكد من حذف طلب الصيانة '{m.get('title')}'؟", 14),
            kit.muted("سيتم حذف الطلب نهائياً.")
        ], tight=True, spacing=10),
        [
            kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"),
            kit.button("تأكيد الحذف", go, "danger")
        ]
    )


def _advance(app, m, nxt):
    def work():
        data = {"status": nxt}
        if nxt == "done":
            data["closed"] = date.today().isoformat()
            if D(m["cost"]) > 0:
                cat = (app.repo.select("expense_categories", {"name": "صيانة"}, limit=1) or [None])[0]
                v = app.fin.pay(D(m["cost"]), m["currency_id"], app.uid, category_id=cat["id"] if cat else None, description=f"صيانة: {m['title']}", role=app.role)
                data["voucher_id"] = v["id"]
        app.repo.update("maintenance", m["id"], data, m["version"]); app.refresh()
    guard(app, work)


def _maint_dialog(app):
    units = app.repo.select("units")
    if not units:
        app.toast("أضف مجموعة وحدات أولاً", True)
        return
    snapshot = InventoryService(app.repo).snapshot(units)
    us = [(u["id"], f"{u['code']} · المتاح {snapshot[u['id']]['vacant']}") for u in units]
    u = kit.dropdown("مجموعة الوحدات", us, us[0][0] if us else None); t = kit.field("العنوان", ""); p = kit.dropdown("الأولوية", [(k, v[0]) for k, v in PRIORITY.items()], "normal")
    unit_count = kit.field("عدد الوحدات الخارجة من المتاح", "0", keyboard=ft.KeyboardType.NUMBER,
                           hint="0 إذا كان الطلب لا يوقف تأجير وحدات")
    tech = kit.field("الفني", ""); cost = kit.field("التكلفة المتوقعة", "0")

    def go(e):
        def work():
            count = int(unit_count.value or 0)
            if count < 0:
                raise ValueError("عدد الوحدات لا يمكن أن يكون سالباً")
            if count:
                InventoryService(app.repo).require_available(int(u.value), count)
            app.repo.insert("maintenance", {"unit_id": int(u.value), "unit_count": count, "title": t.value,
                                             "priority": p.value, "status": "open", "tech_name": tech.value,
                                             "cost": D(cost.value or 0), "currency_id": app.pref["id"],
                                             "opened": date.today().isoformat()})
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "طلب صيانة جديد", ft.Container(ft.Column([u, unit_count, t, p, tech, cost], tight=True, spacing=10), width=400), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])

