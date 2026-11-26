"""البدء (نمط الاتصال)، تسجيل الدخول، انقطاع الاتصال."""
from __future__ import annotations
import flet as ft
from .. import kit
from ..tokens import c
from ... import i18n, config
from ...i18n import t
from ...data.hosted_backend import normalize_hosted_url


def _lang_row(app):
    return ft.Row([kit.tabs([v["name"] for v in i18n.LANGS.values()], list(i18n.LANGS).index(i18n.language()),
                            lambda i: app.set_lang(list(i18n.LANGS)[i]))], alignment=ft.MainAxisAlignment.CENTER)


def _brand_panel(app):
    return ft.Container(ft.Column([ft.Container(kit.text("ش", 28, "bold", color=c("side")), width=56, height=56, bgcolor=c("accent"), border_radius=14, alignment=ft.alignment.center),
                                   kit.text(app.company or "[اسم الشركة]", 26, "bold", color="#FFFFFF"),
                                   kit.text("نظام إدارة وتأجير المجمعات السكنية: العقود والدفعات والصندوق والتقارير في مكان واحد.", 15, color=c("side_muted"))], spacing=14,
                                  alignment=ft.MainAxisAlignment.CENTER), bgcolor=c("side"), padding=40, expand=True)


def start(app):
    """أول تشغيل: اختيار نمط الاتصال."""
    sel = app.state.setdefault("start_mode", "local")
    modes = [("local", "محلي", "SQLite", "بياناتك على هذا الجهاز. الأبسط، يعمل دون إنترنت."),
             ("network", "شبكي", "SQL Server · حاسوب فقط", "قاعدة مشتركة على شبكتك لعدة مستخدمين وفروع."),
             ("hosted", "سيرفر", "PHP + MySQL", "بياناتك على استضافتك؛ أدخل رابطها ثم سجّل الدخول بحسابك.")]
    cards = [ft.Container(ft.Column([kit.text(tt, 17, "bold"), kit.badge(tag, "info"), kit.muted(d, 13)], spacing=8), bgcolor=c("card"), width=270,
                          border=ft.border.all(2 if m == sel else 1, c("primary") if m == sel else c("line")), border_radius=14, padding=16, ink=True,
                          on_click=lambda e, m=m: (app.state.__setitem__("start_mode", m), app.rebuild())) for m, tt, tag, d in modes if not (m == "network" and app.is_mobile)]
    fields = []
    cfg = app.cfg
    if sel == "network":
        n = cfg.setdefault("network", {})
        fields = [kit.field(lb, n.get(k, ""), password=(k == "password"), on_change=lambda e, k=k: n.update({k: e.control.value})) for k, lb in (("server", "الخادم"), ("database", "قاعدة البيانات"), ("user", "المستخدم"), ("password", "كلمة المرور"))]
    elif sel == "hosted":
        h = cfg.setdefault("hosted", {})
        current = h.get("url") or h.get("server", "")
        host_value = current
        def set_host(e):
            h["server"] = e.control.value
            try:
                h["url"], _ = normalize_hosted_url(e.control.value)
                h["allow_http"] = h["url"].startswith("http://")
            except Exception:
                h.pop("url", None)
        host = kit.field("نطاق الاستضافة أو رابط API", host_value, on_change=set_host, hint="مثال: example.com أو https://example.com/api.php")
        fields = [host, kit.muted("أدخل النطاق لاستخدام مجلد complex_api، أو رابط api.php كاملاً إذا كانت الملفات في الجذر.", 12)]

    def go(e):
        if sel == "hosted":
            h = cfg.get("hosted", {})
            try:
                if not h.get("url"):
                    h["url"], _ = normalize_hosted_url(h.get("server", ""))
            except Exception as exc:
                app.toast(str(exc), True)
                return
            h["allow_http"] = h["url"].startswith("http://")
        cfg["mode"] = sel; cfg["configured"] = True; config.save(cfg); app.rebuild()
    return ft.Container(ft.Column([_lang_row(app), kit.text("مرحباً بك", 28, "bold"), kit.muted("اختر طريقة تخزين بياناتك"), ft.Row(cards, wrap=True, spacing=14, alignment=ft.MainAxisAlignment.CENTER),
                                   ft.Container(ft.Column(fields, spacing=10), width=420) if fields else ft.Container(),
                                   kit.muted("يمكنك تغيير نمط الاتصال لاحقاً من الإعدادات.", 12), kit.button("اتصال", go)],
                                  horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=16, scroll=ft.ScrollMode.AUTO), alignment=ft.alignment.center, expand=True, padding=24, bgcolor=c("bg"))


def login(app):
    u = kit.field(t("login.user"), app.cfg.get("last_user", ""), width=360)
    p = kit.field(t("login.pass"), "", password=True, width=360)
    msg = ft.Text("", color=c("danger"), size=13)
    mode_txt = {"local": "محلي", "network": "شبكي", "hosted": "سيرفر · " + app.cfg.get("hosted", {}).get("url", app.cfg.get("hosted", {}).get("server", ""))}[app.cfg["mode"]]

    def go(e):
        def work():
            app.sign_in(u.value.strip(), p.value)
        app.guard_login(work, msg)
    p.on_submit = go
    form = ft.Container(ft.Column([_lang_row(app), kit.text(t("login.title"), 26, "bold"), kit.muted(f"النمط الحالي: {mode_txt}"), u, p,
                                   kit.muted("يُقفل الحساب مؤقتاً بعد 5 محاولات فاشلة.", 12), msg, kit.button(t("login.btn"), go),
                                   ft.TextButton("تغيير نمط الاتصال", on_click=lambda e: (app.cfg.update(configured=False), config.save(app.cfg), app.rebuild())),
                                   kit.muted(f"الإصدار {config.APP_VERSION}", 12)], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                        alignment=ft.alignment.center, expand=True, padding=24, bgcolor=c("bg"))
    if app.is_mobile:
        return form
    return ft.Row([form, _brand_panel(app)], expand=True, spacing=0)


def offline(app):
    return ft.Container(ft.Column([ft.Icon(ft.Icons.WIFI_OFF, size=56, color=c("muted")), kit.text("لا يوجد اتصال بالإنترنت", 24, "bold"),
                                   kit.muted("النمط المستضاف يحتاج اتصالاً دائماً بالخادم. تم إيقاف العمل مؤقتاً حتى لا تضيع أي حركة أو تتعارض مع أجهزة زملائك."),
                                   kit.muted("إعادة المحاولة تلقائياً كل 5 ثوانٍ"), kit.button("إعادة المحاولة الآن", lambda e: app.retry_online()),
                                   kit.info_box("لم تُفقد أي بيانات. الحركات المحفوظة موجودة على الخادم.", "ok")],
                                  horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14), alignment=ft.alignment.center, expand=True, padding=24, bgcolor=c("bg"))
