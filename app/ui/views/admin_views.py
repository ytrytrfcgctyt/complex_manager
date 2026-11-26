"""الإعدادات (العملات/العلامة/المستخدمون/النسخ/الاتصال/الترخيص)، الإشعارات."""
from __future__ import annotations
import os
from datetime import date
from decimal import Decimal
import flet as ft
from .. import kit, tokens
from ..tokens import c
from .common import *
from ...core.money import D, fmt
from ...core import security, backup, licensing
from ... import config
from ...data.hosted_backend import normalize_hosted_url

TABS = ["العملات والمالية", "العلامة التجارية والطباعة", "المستخدمون والصلاحيات", "النسخ الاحتياطي", "الاتصال والمزامنة", "الترخيص والدعم"]
ROLE_AR = {"admin": "مدير", "accountant": "محاسب", "employee": "موظف", "collector": "محصّل"}


def settings(app, tab=None, **_):
    st = app.state.setdefault("settings", {"tab": 0})
    if tab is not None:
        st["tab"] = tab
    fn = [_finance_tab, _branding_tab, _users_tab, _backup_tab, _connection_tab, _license_tab][st["tab"]]
    return kit.page_body([kit.header("الإعدادات", "العملات والضرائب وفئات الوحدات والخصائص"),
                          kit.tabs(TABS, st["tab"], lambda i: (st.update(tab=i), app.refresh())), fn(app)])


def _setting(app, k, default=""):
    r = app.repo.select("settings", {"k": k}, limit=1)
    return r[0]["v"] if r else default


def _set(app, k, v):
    r = app.repo.select("settings", {"k": k}, limit=1)
    if r:
        app.repo.update("settings", r[0]["id"], {"v": str(v)}, r[0]["version"])
    else:
        app.repo.insert("settings", {"k": k, "v": str(v)})


# ------------------------------------------------------------------ العملات والمالية
def _finance_tab(app):
    repo = app.repo
    cur_rows = [[kit.text(x["name"], 14, "bold"), x["code"], fmt(x["rate"], 2 if x["decimals"] else 0), str(x["decimals"]), f"{fmt(1234567.891, int(x['decimals']))} {x['symbol']}",
                 kit.badge("أساسية", "info") if x["is_main"] else (kit.badge("مفضّلة", "ok") if x["is_preferred"] else kit.badge("—", "muted")),
                 ft.TextButton("تعديل", on_click=lambda e, x=x: _currency_dialog(app, x))] for x in repo.select("currencies")]
    tax_rows = [[t["name"], f"{t['pct']}%", ft.TextButton("تعديل", on_click=lambda e, t=t: _tax_dialog(app, t))] for t in repo.select("taxes")]
    cur = {k: v["code"] for k, v in app.cur.items()}
    grp_rows = [[kit.text(g["name"], 14, "bold"), fmt(g["price_month"]), fmt(g["price_day"]), fmt(g["price_night"]), fmt(g["price_hour"]),
                 ft.TextButton("تعديل", on_click=lambda e, g=g: _group_dialog(app, g))] for g in repo.select("unit_groups")]
    prop_rows = [[p["name"], p["kind"], f"{p['diff_type']} {p['diff_value']}"] for p in repo.select("prop_defs")]
    late = ft.Switch(label="غرامة التأخير مفعّلة افتراضياً للعقود الجديدة", value=_setting(app, "late_fee_enabled", "0") == "1",
                     on_change=lambda e: _set(app, "late_fee_enabled", "1" if e.control.value else "0"))
    grace = kit.field("فترة السماح الافتراضية (أيام)", _setting(app, "default_grace_days", "5"), width=240,
                      on_change=lambda e: _set(app, "default_grace_days", e.control.value))
    comm = kit.field("عمولة الإدارة % (اختيارية)", _setting(app, "management_commission_pct", "0"), width=240,
                     on_change=lambda e: _set(app, "management_commission_pct", e.control.value))
    appr = kit.field("حد اعتماد المحاسب (فوقه يلزم المدير)", _setting(app, "approval_threshold", "0"), width=300,
                     on_change=lambda e: _set(app, "approval_threshold", e.control.value))
    return ft.Column([
        kit.section("العملات", kit.table(["العملة", "الرمز", "سعر الصرف", "الخانات العشرية", "مثال التنسيق", "الدور", ""], cur_rows, col_widths=[1.3, .7, 1, 1, 1.5, 1, .7]),
                    kit.button("إضافة عملة", lambda e: _currency_dialog(app, None), "secondary")),
        kit.section("الضرائب والرسوم", ft.Column([kit.table(["الاسم", "النسبة", ""], tax_rows),
                                                   kit.muted("يمكن تغيير نسبة الضريبة عند كل عقد، وتُنسخ إلى العقد.", 12)]), kit.button("إضافة", lambda e: _tax_dialog(app, None), "secondary")),
        kit.section("فئات الوحدات وأسعارها", kit.table(["الفئة", "شهري", "يومي", "بالليلة", "بالساعة", ""], grp_rows), kit.button("إضافة فئة", lambda e: _group_dialog(app, None), "secondary")),
        kit.section("الخصائص الديناميكية (اختيارية)", ft.Column([kit.muted("عرّف خصائص مثل «ركن» أو «بلكونة» وفرق السعر لكل منها"), kit.table(["الخاصية", "النوع", "فرق السعر"], prop_rows, "لا خصائص")]),
                    kit.button("إضافة خاصية", lambda e: _prop_dialog(app), "secondary")),
        kit.section("قواعد مالية", ft.Column([ft.Row([late, grace], wrap=True), ft.Row([comm, appr], wrap=True)], spacing=10)),
        kit.section("المجمعات والمباني", ft.Column([kit.table(["المجمع", "العنوان"], [[x["name"], x["address"] or "—"] for x in repo.select("complexes")], "لا مجمعات"),
                                                    ft.Row([kit.button("إضافة مجمع", lambda e: _complex_dialog(app), "secondary"), kit.button("إضافة بناية", lambda e: _building_dialog(app), "secondary")], wrap=True)], spacing=10)),
    ], spacing=16)


def _currency_dialog(app, x):
    f = {k: kit.field(lb, (x or {}).get(k, d)) for k, lb, d in (("code", "الرمز", ""), ("name", "الاسم", ""), ("symbol", "الرمز المعروض", ""), ("rate", "سعر الصرف مقابل الأساسية", "1"), ("decimals", "الخانات العشرية", "0"))}

    def go(e):
        def work():
            data = {"code": f["code"].value.strip().upper(), "name": f["name"].value, "symbol": f["symbol"].value, "rate": D(f["rate"].value or 1), "decimals": int(f["decimals"].value or 0)}
            app.repo.update("currencies", x["id"], data, x["version"]) if x else app.repo.insert("currencies", {**data, "is_main": False, "is_preferred": False})
            app.page.close(dlg); app.reload_currencies(); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "العملة", ft.Container(ft.Column(list(f.values()), tight=True, spacing=10), width=380), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


def _tax_dialog(app, t):
    n = kit.field("الاسم", (t or {}).get("name", "")); p = kit.field("النسبة %", (t or {}).get("pct", "0"))

    def go(e):
        def work():
            d = {"name": n.value, "pct": D(p.value or 0)}
            app.repo.update("taxes", t["id"], d, t["version"]) if t else app.repo.insert("taxes", d)
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "ضريبة/رسم", ft.Container(ft.Column([n, p], tight=True, spacing=10), width=340), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


def _group_dialog(app, g):
    f = {k: kit.field(lb, (g or {}).get(k, "")) for k, lb in (("name", "اسم الفئة"), ("price_month", "السعر الشهري"), ("price_day", "اليومي"), ("price_night", "بالليلة"), ("price_hour", "بالساعة"))}

    def go(e):
        def work():
            d = {"name": f["name"].value, **{k: D(f[k].value or 0) for k in ("price_month", "price_day", "price_night", "price_hour")}, "currency_id": app.pref["id"]}
            app.repo.update("unit_groups", g["id"], d, g["version"]) if g else app.repo.insert("unit_groups", d)
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "فئة وحدات", ft.Container(ft.Column(list(f.values()), tight=True, spacing=10), width=380), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


def _prop_dialog(app):
    n = kit.field("اسم الخاصية", ""); k = kit.dropdown("النوع", [("bool", "نعم/لا"), ("number", "رقم"), ("text", "نص")], "bool")
    dt = kit.dropdown("فرق السعر", [("none", "بلا"), ("amount", "مبلغ"), ("percent", "نسبة")], "none"); dv = kit.field("القيمة", "0")

    def go(e):
        guard(app, lambda: (app.repo.insert("prop_defs", {"name": n.value, "kind": k.value, "diff_type": dt.value, "diff_value": D(dv.value or 0)}), app.page.close(dlg), app.refresh()))
    dlg = open_dialog(app, "خاصية", ft.Container(ft.Column([n, k, dt, dv], tight=True, spacing=10), width=360), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


def _complex_dialog(app):
    n = kit.field("اسم المجمع", ""); a = kit.field("العنوان", "")
    owners = [(o["id"], o["name"]) for o in app.repo.select("owners")]
    o = kit.dropdown("المالك", owners, owners[0][0] if owners else None)

    def go(e):
        guard(app, lambda: (app.repo.insert("complexes", {"name": n.value, "address": a.value, "owner_id": int(o.value) if o.value else None}), app.page.close(dlg), app.refresh()))
    dlg = open_dialog(app, "مجمع جديد", ft.Container(ft.Column([n, a, o], tight=True, spacing=10), width=360), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


def _building_dialog(app):
    cs = [(x["id"], x["name"]) for x in app.repo.select("complexes")]
    if not cs:
        app.toast("أضف مجمعاً أولاً", True); return
    n = kit.field("اسم البناية", ""); cc = kit.dropdown("المجمع", cs, cs[0][0])

    def go(e):
        guard(app, lambda: (app.repo.insert("buildings", {"complex_id": int(cc.value), "name": n.value}), app.page.close(dlg), app.refresh()))
    dlg = open_dialog(app, "بناية جديدة", ft.Container(ft.Column([cc, n], tight=True, spacing=10), width=340), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


# ------------------------------------------------------------------ العلامة التجارية والطباعة
def _branding_tab(app):
    name = kit.field("اسم الشركة (يظهر في السندات والتقارير)", _setting(app, "company_name"), expand=True)
    color = kit.field("اللون الأساسي (HEX)", app.cfg.get("brand", "#0B6B63"), width=200)
    modes = [("color", "ملوّن"), ("dark", "ليلي"), ("light", "مضيء")]
    cur_mode = app.cfg.get("theme_mode", "color")
    printer_v = kit.dropdown("طابعة السندات", [("thermal", "طابعة حرارية 80 مم"), ("a4", "A4")], _setting(app, "voucher_printer", "thermal"), lambda e: _set(app, "voucher_printer", e.control.value), width=260)
    tmpl = kit.dropdown("قالب السند", [("short_qr", "مختصر مع QR"), ("full", "كامل")], _setting(app, "voucher_template", "short_qr"), lambda e: _set(app, "voucher_template", e.control.value), width=260)

    def save(e):
        guard(app, lambda: (_set(app, "company_name", name.value), app.cfg.update(brand=color.value.strip() or "#0B6B63"), config.save(app.cfg), app.apply_theme(), app.toast("تم الحفظ"), app.refresh()))
    prev = ft.Container(ft.Column([ft.Row([ft.Container(kit.text((name.value or "ش")[0], 18, "bold", color=c("side")), width=40, height=40, bgcolor=c("accent"), border_radius=10, alignment=ft.alignment.center),
                                          kit.text(name.value or "[اسم الشركة]", 16, "bold")]), kit.muted("رصيد الصندوق"), kit.text("48,250,000 د.ع", 20, "bold"), kit.button("زر أساسي")], spacing=8),
                        bgcolor=c("card"), border=ft.border.all(1, c("line")), border_radius=14, padding=16, width=280)
    return ft.Column([
        kit.section("هوية الزبون", ft.Column([ft.Row([name, color], wrap=True), ft.Row([kit.muted("الشعار (PNG/SVG):"), kit.button("رفع شعار", lambda e: app.pick_logo(), "secondary")]),
                                              kit.muted("وضع العرض"), kit.tabs([m[1] for m in modes], [m[0] for m in modes].index(cur_mode), lambda i: app.set_theme_mode(modes[i][0])),
                                              kit.muted("الألوان والخطوط والمسافات تُقرأ كلها من ملف ثيم واحد (app/ui/tokens.py)، فتغيير الوضع أو العلامة لا يمس الشاشات.", 12),
                                              kit.button("حفظ", save)], spacing=12)),
        kit.section("الطباعة", ft.Row([printer_v, tmpl], wrap=True)), kit.section("معاينة", prev)], spacing=16)


# ------------------------------------------------------------------ المستخدمون والصلاحيات
def _users_tab(app):
    if app.cfg["mode"] == "local":
        return kit.info_box("المستخدمون والصلاحيات متاحة في النمطين الشبكي والمستضاف فقط. في المحلي مستخدم واحد.", "warn")
    users = app.repo.select("users")
    rows = [[kit.text(u["full_name"] or u["username"], 14, "bold"), ROLE_AR.get(u["role"], u["role"]), str(u["branch_id"] or "—"), kit.badge("نشط" if u["active"] else "معطّل", "ok" if u["active"] else "muted"),
             ft.TextButton("تعطيل" if u["active"] else "تفعيل", on_click=lambda e, u=u: guard(app, lambda: (app.repo.update("users", u["id"], {"active": not u["active"]}, u["version"]), app.refresh())))] for u in users]
    m = security.permissions_matrix()
    mods = [("units", "الوحدات"), ("tenants", "المستأجرون"), ("contracts", "العقود"), ("vouchers", "السندات"), ("payroll_lines", "الرواتب"), ("settings", "الإعدادات")]
    mrows = [[lb] + [m[r].get(t, "") or "—" for r in ("admin", "accountant", "employee", "collector")] for t, lb in mods]
    return ft.Column([kit.section("المستخدمون", kit.table(["المستخدم", "الدور", "الفرع", "الحالة", ""], rows), kit.button("إضافة مستخدم", lambda e: _user_dialog(app), "primary")),
                      kit.section("مصفوفة الصلاحيات", ft.Column([kit.muted("r عرض · c إضافة · u تعديل · a اعتماد · d حذف"), kit.table(["الوحدة", "مدير", "محاسب", "موظف", "محصّل"], mrows)])),
                      kit.info_box("الحذف النهائي للمدير حصراً. المبالغ الكبيرة تتطلب اعتماد المدير. كل حركة تُسجَّل في سجل التدقيق.")], spacing=16)


def _user_dialog(app):
    u = kit.field("اسم المستخدم", ""); n = kit.field("الاسم الكامل", ""); p = kit.field("كلمة المرور (4 أحرف فأكثر)", "", password=True)
    r = kit.dropdown("الدور", list(ROLE_AR.items()), "employee")

    def go(e):
        def work():
            if len(p.value) < 4:
                raise ValueError("كلمة المرور يجب أن تكون 4 أحرف على الأقل")
            app.repo.insert("users", {"username": u.value.strip(), "full_name": n.value, "role": r.value, "password_hash": security.hash_password(p.value), "active": True})
            app.page.close(dlg); app.refresh()
        guard(app, work)
    dlg = open_dialog(app, "مستخدم جديد", ft.Container(ft.Column([u, n, r, p], tight=True, spacing=10), width=380), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("حفظ", go)])


# ------------------------------------------------------------------ النسخ الاحتياطي
def _backup_tab(app):
    if app.cfg["mode"] == "hosted":
        return kit.info_box("النسخ الاحتياطي غير مطلوب في النمط المستضاف؛ النسخ على مسؤولية الاستضافة.", "info")
    d = app.cfg.get("backup_dir") or os.path.join(config.data_dir(), "backups")
    items = backup.list_backups(d)
    pw = kit.field("كلمة مرور التشفير", app.cfg.get("backup_pw", ""), password=True, width=260, on_change=lambda e: app.cfg.update(backup_pw=e.control.value))
    keep = kit.field("عدد النسخ المحفوظة", str(app.cfg.get("backup_keep", 30)), width=200, on_change=lambda e: app.cfg.update(backup_keep=int(e.control.value or 30)))
    rows = [[i["time"], "مشفّرة" if i["file"].endswith(".cmbk") else "SQL Server", f"{i['size'] // 1024} KB", kit.badge("سليمة", "ok"), ft.TextButton("استعادة", on_click=lambda e, i=i: _restore(app, os.path.join(d, i["file"])))] for i in items]

    def now(e):
        def work():
            if not app.cfg.get("backup_pw"):
                raise ValueError("حدّد كلمة مرور التشفير أولاً")
            config.save(app.cfg)
            f = backup.create_backup(app.repo, d, app.cfg["backup_pw"], keep=int(app.cfg.get("backup_keep", 30)), label="manual")
            app.toast("تم إنشاء النسخة"); app.refresh()
        guard(app, work)
    return ft.Column([ft.Row([kit.kpi("آخر نسخة", items[0]["time"] if items else "—"), kit.kpi("عدد النسخ", str(len(items))), kit.kpi("المجلد", d)], spacing=12),
                      kit.section("الجدولة والتشفير", ft.Column([ft.Row([pw, keep], wrap=True), kit.muted(f"مجلد الحفظ: {d}"), kit.button("نسخة احتياطية الآن", now)], spacing=10)),
                      kit.section("النسخ المحفوظة", kit.table(["التاريخ", "النوع", "الحجم", "التحقق", ""], rows, "لا نسخ بعد")),
                      kit.info_box("قبل أي استعادة يُنشئ النظام نسخة تلقائية. الاستعادة تتطلب موافقة المدير.")], spacing=16)


def _restore(app, path):
    def go(e):
        def work():
            if app.role != "admin":
                raise PermissionError("الاستعادة للمدير فقط")
            backup.create_backup(app.repo, os.path.dirname(path), app.cfg["backup_pw"], label="pre_restore")
            app.repo.close() if hasattr(app.repo, "close") else None
            backup.restore_backup(path, app.cfg["backup_pw"], app.repo.path, getattr(app.repo, "files_dir", None))
            app.page.close(dlg); app.toast("تمت الاستعادة. أعد تشغيل التطبيق.")
        guard(app, work)
    dlg = open_dialog(app, "استعادة نسخة", kit.muted("ستُستبدل البيانات الحالية بالنسخة المختارة (مع نسخة أمان قبلها). متابعة؟"), [kit.button("إلغاء", lambda e: app.page.close(dlg), "secondary"), kit.button("استعادة", go, "danger")])


# ------------------------------------------------------------------ الاتصال والمزامنة
def _connection_tab(app):
    mode = app.cfg["mode"]
    sel = app.state.get("conn_mode", mode)
    modes = [("local", "محلي (SQLite)", "بياناتك على هذا الجهاز. الأبسط، ويدعم الجوال."), ("network", "شبكي (SQL Server)", "حاسوب فقط: قاعدة مشتركة على شبكتك، متعدد المستخدمين والفروع."),
             ("hosted", "سيرفر (PHP + MySQL)", "أدخل النطاق أو رابط api.php الكامل.")]
    cards = [ft.Container(ft.Column([kit.text(t, 15, "bold"), kit.muted(d, 12),
                                     kit.badge("الحالي", "ok") if m == mode else kit.badge("محدد", "info") if m == sel else ft.Container()], spacing=6), bgcolor=c("card"), width=260,
                          border=ft.border.all(2 if m == sel else 1, c("primary") if m == sel else c("line")), border_radius=14, padding=14, ink=True,
                          on_click=lambda e, m=m: (app.state.__setitem__("conn_mode", m), app.refresh())) for m, t, d in modes if not (m == "network" and app.is_mobile)]
    cfg = app.cfg
    f = []
    if sel == "network":
        n = cfg.get("network", {})
        f = [kit.field("الخادم", n.get("server", ""), on_change=lambda e: cfg.setdefault("network", {}).update(server=e.control.value)), kit.field("قاعدة البيانات", n.get("database", ""), on_change=lambda e: cfg.setdefault("network", {}).update(database=e.control.value)),
             kit.field("المستخدم", n.get("user", ""), on_change=lambda e: cfg.setdefault("network", {}).update(user=e.control.value)), kit.field("كلمة المرور", n.get("password", ""), password=True, on_change=lambda e: cfg.setdefault("network", {}).update(password=e.control.value))]
    elif sel == "hosted":
        h = cfg.get("hosted", {})
        host_value = h.get("url") or h.get("server", "")
        def set_host(e):
            target = cfg.setdefault("hosted", {})
            target["server"] = e.control.value
            try:
                target["url"], _ = normalize_hosted_url(e.control.value)
                target["allow_http"] = target["url"].startswith("http://")
            except Exception:
                target.pop("url", None)
        f = [kit.field("نطاق الاستضافة أو رابط API", host_value, on_change=set_host, hint="مثال: example.com أو https://example.com/api.php"),
             kit.muted("أدخل عنوان الخادم فقط؛ يستخدم التطبيق HTTPS تلقائيًا للنطاقات العامة.", 12)]
    connection_box = ft.Container()
    if sel != mode:
        connection_box = kit.section("تطبيق اتصال السيرفر", ft.Column([
            kit.info_box("أدخل رابط السيرفر وافحصه؛ بعد نجاح الاتصال سيستخدم التطبيق قاعدة البيانات الجاهزة على الخادم.", "info"),
            kit.button("اختبار الاتصال وتفعيله", lambda e: _connect_mode(app, sel), "primary")], spacing=10))
    actions = []
    if sel == mode:
        def save_connection(e):
            def work():
                if sel == "hosted":
                    h = cfg.setdefault("hosted", {})
                    if not h.get("url"):
                        h["url"], _ = normalize_hosted_url(h.get("server", ""))
                    h["allow_http"] = h["url"].startswith("http://")
                    from ..factory import make_repo
                    probe = make_repo({**cfg, "mode": "hosted"})
                    probe.ping()
                config.save(cfg)
                app.toast("تم اختبار الاتصال وحفظ إعداداته. سجّل الدخول مجدداً لتطبيق الاتصال الجديد." if sel == "hosted" else "تم حفظ إعدادات الاتصال")
                if sel == "hosted":
                    app.logout()
            guard(app, work)
        actions.append(kit.button("اختبار الاتصال وحفظ الإعدادات" if sel == "hosted" else "حفظ إعدادات الاتصال", save_connection, "primary"))
    return ft.Column([ft.Row(cards, wrap=True, spacing=12), kit.card(ft.Column(f + [kit.muted("رابط API هو مسار api.php على الخادم. HTTP مسموح للتطوير على الجهاز فقط؛ استخدم HTTPS قبل توصيل أجهزة أخرى.", 12)] + actions, spacing=10)) if f else ft.Container(), connection_box], spacing=16)


def _connect_mode(app, new_mode):
    from ..factory import make_repo
    def work():
        new_cfg = {**app.cfg, "mode": new_mode}
        dst = make_repo(new_cfg)
        dst.init_schema()
        if dst.mode != "hosted":
            from ...core import seed
            seed.seed_defaults(dst)
        config.save(new_cfg); app.cfg = new_cfg
        app.toast("نجح الاتصال. سجّل الدخول لاستخدام السيرفر الجديد.")
        app.logout()
    guard(app, work)


# ------------------------------------------------------------------ الترخيص والدعم
def _license_tab(app):
    st = app.license_state
    key = kit.field("مفتاح التفعيل", "", expand=True)
    label = {"trial": "فترة تجريبية · كل الميزات", "active": "مُفعَّل (دائم)", "subscription": "اشتراك شهري", "expired": "انتهت الفترة التجريبية", "subscription_expired": "انتهى الاشتراك", "invalid": "ترخيص غير صالح", "unknown": "لم يُتحقق بعد"}
    days = st.days_left if st else None
    box = ft.Column([kit.text(label.get(st.status if st else "unknown", ""), 18, "bold"), kit.muted(f"متبقٍ {days} يوماً" if days is not None else (st.message if st else "")),
                     kit.progress(days / 30 if days is not None and st and st.kind == "trial" else 1)], spacing=8)

    def act(e):
        guard(app, lambda: (app.activate_license(key.value.strip()), app.refresh()))
    did = app.lic.device_id[:9] if app.lic else "—"
    return ft.Column([kit.info_box("التحقق من الترخيص يتم من الخادم المركزي، لا من ساعة الجهاز."),
                      kit.section("حالة الترخيص", ft.Column([box, ft.Row([key, kit.button("تفعيل", act)]), kit.muted("المحلي والشبكي: تفعيل دائم بعد التجربة. المستضاف: اشتراك شهري.", 12)], spacing=10)),
                      kit.section("التحديثات", ft.Column([kit.text(f"الإصدار الحالي {config.APP_VERSION}", 14, "bold"),
                                                           kit.muted("التحديث التلقائي الصامت: غير مُنجَز بعد في هذه النسخة. التحديث يدوي حالياً."), kit.button("فحص يدوي", lambda e: app.check_update(), "secondary")], spacing=8)),
                      kit.section("الدعم الفني عن بُعد (حاسوب فقط)", ft.Column([kit.kv("معرّف الجهاز", did), kit.info_box("جلسة التحكم عن بُعد (RustDesk) لم تُدمج بعد. المتاح حالياً: إرسال سجل الأخطاء.", "warn"),
                                                                                  kit.button("إرسال سجل الأخطاء للدعم", lambda e: app.export_error_log(), "secondary")], spacing=8))], spacing=16)


# ------------------------------------------------------------------ الإشعارات
def notifications(app):
    st = app.state.setdefault("notif", {"tab": 0})
    tabs_l = ["الكل", "نشاط الفريق", "من مزوّد النظام"]
    items = []
    for a in app.announcements:
        items.append(("vendor", a["level"], a["title"], a["body"], ""))
    if app.repo.mode != "local":
        from ...core.sync import describe
        for ch in app.repo.changes_since(max(0, app.last_change - 40))[-30:]:
            k, p = describe(ch)
            items.append(("team", "info", f"تحديث في {p['table']}", f"{p['op']} #{p['id']}", ""))
    for u in app.local_notes:
        items.append(("team", "info", u, "", ""))
    shown = [i for i in items if st["tab"] == 0 or (st["tab"] == 1 and i[0] == "team") or (st["tab"] == 2 and i[0] == "vendor")]
    cards = []
    for src, lvl, title, body, _ in shown:
        kind = {"critical": "danger", "warning": "warn"}.get(lvl, "info")
        cards.append(kit.card(ft.Column([ft.Row([kit.badge({"vendor": "المزوّد", "team": "الفريق"}[src], "muted"), kit.badge({"critical": "حرج", "warning": "تنبيه"}.get(lvl, "معلومة"), kind)]), kit.text(title, 15, "bold"), kit.muted(body)], spacing=6), padding=14))
    return kit.page_body([kit.header("الإشعارات", "نشاط فريقك، وإعلانات من مزوّد النظام"), kit.tabs(tabs_l, st["tab"], lambda i: (st.update(tab=i), app.refresh())),
                          *(cards or [kit.card(kit.muted("لا إشعارات"))]),
                          kit.section("إعدادات الإشعارات", ft.Column([ft.Switch(label="إشعار ظاهر داخل التطبيق", value=True, disabled=True), ft.Switch(label="إشعار الجوال (Push) — غير مفعّل بعد (يحتاج Firebase)", value=False, disabled=True),
                                                                      kit.muted("نص الإشعار عام ولا يحمل مبالغ أو أسماء. تُجلب التفاصيل عند فتح التطبيق.", 12)], spacing=4))])
