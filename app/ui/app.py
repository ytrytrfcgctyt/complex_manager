"""الواجهة الرئيسية: القشرة (قائمة جانبية/شريط علوي/تنقّل سفلي للجوال) وتوجيه الشاشات.
المنطق كله في app/core (مُختبَر). هذه الطبقة تربط الخدمات بالشاشات المصممة في design/.
"""
from __future__ import annotations
import csv
import os
import threading
import traceback
import webbrowser
from datetime import date, datetime
import flet as ft
from .. import config, i18n
from ..core import security, seed, licensing
from ..core.sync import ChangePoller
from ..core.announcements import AnnouncementClient
from ..data.errors import AppError, OfflineError, AuthError, ValidationError
from . import kit, tokens
from .tokens import c
from .factory import make_repo, Services
from .views import common, core_views, contract_wizard, money_views, admin_views, auth_views, mobile_views

NAV = [("dashboard", "لوحة التحكم"), ("units", "الوحدات"), ("calendar", "الحجوزات"), ("contracts", "العقود"), ("tenants", "المستأجرون"),
       ("finance", "المالية"), ("payroll", "الرواتب"), ("reports", "التقارير"), ("maintenance", "الصيانة"), ("owners", "الملاك"),
       ("notifications", "الإشعارات"), ("settings", "الإعدادات")]
MOBILE_NAV = [("m_dashboard", "الرئيسية", ft.Icons.HOME_OUTLINED), ("m_units", "الوحدات", ft.Icons.APARTMENT), ("m_contracts", "العقود", ft.Icons.DESCRIPTION_OUTLINED),
              ("m_finance", "المالية", ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED), ("m_more", "المزيد", ft.Icons.MENU)]
VIEWS = {"dashboard": core_views.dashboard, "units": core_views.units, "calendar": core_views.calendar, "contracts": core_views.contracts, "tenants": core_views.tenants,
         "contract_wizard": contract_wizard.contract_wizard, "finance": money_views.finance, "voucher": money_views.voucher, "payroll": money_views.payroll,
         "reports": money_views.reports, "maintenance": money_views.maintenance, "owners": money_views.owners, "notifications": admin_views.notifications,
         "settings": admin_views.settings, "m_dashboard": mobile_views.m_dashboard, "m_units": mobile_views.m_units, "m_contracts": mobile_views.m_contracts,
         "m_finance": mobile_views.m_finance, "m_collect": mobile_views.m_collect, "m_more": mobile_views.m_more}
MOBILE_W = 760


class PageProxy:
    """يوحّد open/close للحوارات عبر إصدارات Flet المختلفة."""
    def __init__(self, page):
        object.__setattr__(self, "_p", page)

    def __getattr__(self, n):
        return getattr(self._p, n)

    def __setattr__(self, n, v):
        setattr(self._p, n, v)

    def open(self, ctl):
        p = self._p
        if hasattr(p, "open"):
            return p.open(ctl)
        if hasattr(p, "show_dialog"):
            return p.show_dialog(ctl)
        p.dialog = ctl; ctl.open = True; p.update()

    def close(self, ctl):
        p = self._p
        if hasattr(p, "close"):
            return p.close(ctl)
        if hasattr(p, "pop_dialog"):
            return p.pop_dialog()
        ctl.open = False; p.update()


class App:
    def __init__(self, page: ft.Page):
        self.page = PageProxy(page)
        self.raw = page
        self.cfg = config.load()
        self.state: dict = {}
        self.user: dict | None = None
        self.repo = None
        self.view = "dashboard"
        self.params: dict = {}
        self.license_state = None
        self.lic = None
        self.announcements: list = []
        self.local_notes: list = []
        self.last_change = 0
        self.company = ""
        self.poller = None
        self.offline_flag = False
        self.cur: dict = {}
        self.pref: dict = {}
        i18n.set_language(self.cfg.get("lang", "ar"))
        self.apply_theme()
        page.title = i18n.t("app.name")
        page.padding = 0
        page.on_resize = self._on_resize
        self._was_mobile = self.is_mobile
        self.rebuild()

    # ------------------------------------------------------------ خصائص
    @property
    def is_mobile(self) -> bool:
        w = self.raw.width or 1200
        return w < MOBILE_W or self.raw.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS)

    @property
    def uid(self):
        return (self.user or {}).get("id")

    @property
    def role(self):
        return (self.user or {}).get("role", "admin")

    # ------------------------------------------------------------ مظهر ولغة
    def apply_theme(self):
        mode = self.cfg.get("theme_mode", "color")
        tokens.set_mode("dark" if mode == "dark" else "light", None if mode == "light" else self.cfg.get("brand"))
        self.raw.bgcolor = c("bg")
        self.raw.theme_mode = ft.ThemeMode.DARK if mode == "dark" else ft.ThemeMode.LIGHT
        # Relative to Flet's default assets directory so it works in source and
        # in packaged desktop/mobile builds.
        self.raw.fonts = {"Cairo": "fonts/Cairo-Regular.ttf"}
        self.raw.theme = ft.Theme(color_scheme_seed=c("primary"), font_family="Cairo", use_material3=True)
        self.raw.dark_theme = ft.Theme(color_scheme_seed=c("primary"), font_family="Cairo", use_material3=True)

    def set_theme_mode(self, mode):
        self.cfg["theme_mode"] = mode; config.save(self.cfg); self.apply_theme(); self.rebuild()

    def set_lang(self, lang):
        self.cfg["lang"] = lang; config.save(self.cfg); i18n.set_language(lang); self.rebuild()

    def _on_resize(self, e):
        if self.is_mobile != self._was_mobile:
            self._was_mobile = self.is_mobile
            if self.user:
                self.view = "m_dashboard" if self.is_mobile else "dashboard"
            self.rebuild()

    # ------------------------------------------------------------ بناء الواجهة
    def rebuild(self):
        p = self.raw
        p.rtl = i18n.is_rtl()
        p.bgcolor = c("bg")
        # clean() unmounts controls as well as clearing the root list. Clearing
        # page.controls directly leaves old controls registered with Flet and
        # can make each refresh appear as another copy of the whole screen.
        p.clean()
        try:
            if not self.cfg.get("configured") and self.cfg["mode"] != "local" or not self.cfg.get("configured"):
                p.add(auth_views.start(self))
            elif not self.user:
                p.add(auth_views.login(self))
            elif self.offline_flag:
                p.add(auth_views.offline(self))
            else:
                p.add(self.shell())
        except OfflineError:
            self.go_offline(); return
        except Exception as e:
            self.log_error(e)
            p.add(ft.Container(ft.Column([kit.text("حدث خطأ غير متوقع", 20, "bold"), kit.muted(str(e)), kit.button("العودة للرئيسية", lambda ev: self.go("m_dashboard" if self.is_mobile else "dashboard"))]), padding=24))
        p.update()

    def dispatch_ui(self, callback):
        """Run a callback on Flet's event loop when called by a worker thread."""
        async def run_callback():
            callback()

        try:
            self.raw.run_task(run_callback)
        except Exception:
            # During shutdown the page loop may already be unavailable.
            pass

    def refresh(self):
        self.rebuild()

    def go(self, view, **params):
        self.view, self.params = view, params
        self.rebuild()

    def toast(self, msg, error=False):
        sb = ft.SnackBar(ft.Text(msg), bgcolor=c("danger") if error else None)
        try:
            self.page.open(sb)
        except Exception:
            pass

    def log_error(self, e):
        try:
            with open(os.path.join(config.data_dir(), "errors.log"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\n{traceback.format_exc()}\n")
        except Exception:
            pass

    # ------------------------------------------------------------ القشرة
    def current_view(self):
        view = self.view
        if self.license_state is not None and not self.license_state.usable and view != "settings":
            view, self.params = "settings", {"tab": 5}
            self.view = "settings"
        fn = VIEWS.get(view)
        return fn(self, **self.params) if self.params else fn(self)

    def shell(self):
        body = ft.Container(self.current_view(), expand=True, padding=12 if self.is_mobile else ft.padding.symmetric(horizontal=32, vertical=24))
        if self.is_mobile:
            idx = next((i for i, (k, *_r) in enumerate(MOBILE_NAV) if k == self.view), None)
            bar = ft.NavigationBar(selected_index=idx if idx is not None else 4, bgcolor=c("card"),
                                   destinations=[ft.NavigationBarDestination(icon=ic, label=lb) for _k, lb, ic in MOBILE_NAV],
                                   on_change=lambda e: self.go(MOBILE_NAV[e.control.selected_index][0]))
            top = ft.Container(ft.Row([kit.text(self.company or "[اسم الشركة]", 17, "bold"), self.bell()], alignment=ft.MainAxisAlignment.SPACE_BETWEEN), padding=12, bgcolor=c("card"))
            return ft.Column([top, body, bar], expand=True, spacing=0)
        return ft.Row([self.sidebar(), ft.Column([self.topbar(), body], expand=True, spacing=0)], expand=True, spacing=0)

    def sidebar(self):
        items = []
        for k, lb in NAV:
            on = self.view == k or (k == "contracts" and self.view == "contract_wizard") or (k == "finance" and self.view == "voucher")
            items.append(ft.Container(ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=c("side") if on else c("side_muted")),
                                              kit.text(lb, 15, "bold" if on else None, color=c("side") if on else c("side_text"))], spacing=12),
                                      bgcolor=c("accent") if on else None, border_radius=10, padding=ft.padding.symmetric(horizontal=12, vertical=12), ink=True,
                                      on_click=lambda e, k=k: self.go(k)))
        st = self.license_state
        lic_txt = {"trial": "تجريبي", "active": "مُفعَّل", "subscription": "اشتراك", "expired": "منتهٍ", "subscription_expired": "منتهٍ", "invalid": "غير صالح"}.get(st.status if st else "", "وضع التطوير")
        lic = ft.Container(ft.Column([kit.text(f"الترخيص: {lic_txt}", 13, "mid", color=c("side_text")),
                                      kit.text(f"متبقٍ {st.days_left} يوماً" if st and st.days_left is not None else "", 12, color=c("side_muted")),
                                      ft.ProgressBar(value=(st.days_left / 30) if st and st.days_left is not None and st.kind == "trial" else 1, color=c("accent"), bgcolor=c("side"), height=6)], spacing=6),
                           bgcolor=c("side2"), border_radius=12, padding=12, ink=True, on_click=lambda e: self.go("settings", tab=5))
        head = ft.Row([ft.Container(kit.text((self.company or "ش")[0], 18, "bold", color=c("side")), width=40, height=40, bgcolor=c("accent"), border_radius=10, alignment=ft.alignment.center),
                       ft.Column([kit.text(self.company or "[اسم الشركة]", 16, "bold", color=c("side_text")), kit.text("إدارة المجمعات السكنية", 12, color=c("side_muted"))], spacing=0)], spacing=12)
        return ft.Container(ft.Column([head, ft.Column(items, spacing=4, scroll=ft.ScrollMode.AUTO, expand=True), lic], spacing=20), width=248, bgcolor=c("side"), padding=ft.padding.symmetric(horizontal=16, vertical=24))

    def bell(self):
        n = sum(1 for a in self.announcements if not a["read"]) + len(self.local_notes)
        return ft.Container(ft.Row([ft.Icon(ft.Icons.NOTIFICATIONS_OUTLINED, color=c("text")), kit.badge(str(n), "danger") if n else ft.Container()], spacing=4), ink=True, on_click=lambda e: self.go("notifications"), padding=8)

    def topbar(self):
        search = ft.TextField(hint_text="بحث عن مستأجر أو وحدة أو عقد", prefix_icon=ft.Icons.SEARCH, dense=True, border_radius=10, border_color=c("border"), width=340, on_submit=self.global_search)
        cur = kit.dropdown("", [(k, f"العملة: {v['symbol']}") for k, v in self.cur.items()], self.pref.get("id"), self.set_pref, width=150)
        lang = kit.dropdown("", [(k, v["name"]) for k, v in i18n.LANGS.items()], i18n.language(), lambda e: self.set_lang(e.control.value), width=130)
        branch = ""
        return ft.Container(ft.Row([ft.Column([kit.muted(common.today_label() + branch, 13)], spacing=0), ft.Row([search, cur, lang, self.bell()], spacing=10)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
                            padding=ft.padding.symmetric(horizontal=32, vertical=12), bgcolor=c("bg"))

    def set_pref(self, e):
        def work():
            new = int(e.control.value)
            for k, v in self.cur.items():
                self.repo.update("currencies", k, {"is_preferred": k == new}, v["version"])
            self.reload_currencies(); self.refresh()
        common.guard(self, work)

    def global_search(self, e):
        q = e.control.value
        self.state["tenants"] = {"q": q, "sel": None}
        self.state["units"] = {"q": q, "status": "all"}
        self.go("tenants")

    def announcement_banner(self):
        crit = [a for a in self.announcements if not a["read"] and a["level"] != "info"] or [a for a in self.announcements if not a["read"]]
        if not crit:
            return None
        a = crit[0]
        return ft.Container(ft.Row([ft.Column([kit.text(a["title"], 14, "bold"), kit.muted(a["body"], 13)], spacing=2, expand=True),
                                    kit.button("تم", lambda e: (a.__setitem__("read", True), self.ann_client.mark_read(a["id"]) if getattr(self, "ann_client", None) else None, self.refresh()), "secondary")]),
                            bgcolor=c("warn_bg") if a["level"] != "info" else c("info_bg"), border_radius=12, padding=14)

    # ------------------------------------------------------------ الدخول والجلسة
    def connect(self):
        if self.repo is None:
            self.repo = make_repo(self.cfg)
            self.repo.init_schema()
            if self.cfg["mode"] != "hosted":
                seed.seed_defaults(self.repo)

    def sign_in(self, username, password):
        self.connect()
        mode = self.cfg["mode"]
        if mode == "local":
            self.user = {"id": None, "username": "local", "full_name": "المدير", "role": "admin"}
        elif mode == "hosted":
            self.user = self.repo.login(username, password)
        else:
            self.user = security.login(self.repo, username, password)
            self.repo.set_user(self.user["id"])
        self.cfg["last_user"] = username; config.save(self.cfg)
        self.after_login()
        self.view = "m_dashboard" if self.is_mobile else "dashboard"
        self.rebuild()

    def guard_login(self, fn, msg_ctl):
        try:
            fn()
        except OfflineError:
            msg_ctl.value = "لا يوجد اتصال بالخادم"; msg_ctl.update()
        except AppError as e:
            extra = f" المحاولات المتبقية: {e.extra.get('remaining')}" if getattr(e, "extra", None) and "remaining" in e.extra else ""
            msg_ctl.value = str(e) + extra; msg_ctl.update()
        except Exception as e:
            self.log_error(e); msg_ctl.value = f"تعذر الاتصال: {e}"; msg_ctl.update()

    def auto_enter_local(self):
        """النمط المحلي مستخدم واحد: يدخل مباشرة دون شاشة دخول."""
        self.sign_in("", "")

    def after_login(self):
        r = self.repo
        self.svc = Services(r)
        self.fin, self.cs, self.rep = self.svc.finance, self.svc.contracts, self.svc.reports
        from ..core.booking import BookingService
        from ..core.payroll import PayrollService
        self.bk, self.pr = BookingService(r), PayrollService(r, self.fin)
        self.reload_currencies()
        cn = r.select("settings", {"k": "company_name"}, limit=1)
        self.company = cn[0]["v"] if cn else ""
        self.cs.refresh_statuses()
        self.setup_license()
        if self.cfg["mode"] != "local":
            self.last_change = (r.select("change_log", order="id desc", limit=1) or [{"id": 0}])[0]["id"]
            self.poller = ChangePoller(r, self.on_remote_changes, on_offline=self.go_offline, start_seq=self.last_change, my_user_id=self.uid)
            self.poller.start()

    def reload_currencies(self):
        self.cur = {x["id"]: x for x in self.repo.select("currencies")}
        if not self.cur:
            raise ValidationError("قاعدة البيانات لا تحتوي عملة. أضف العملة IQD إلى جدول العملات ثم سجّل الدخول مجدداً.")
        self.pref = next((x for x in self.cur.values() if x["is_preferred"]), next(iter(self.cur.values())))

    def logout(self):
        try:
            if self.poller:
                self.poller.stop()
            if self.repo is not None and hasattr(self.repo, "logout"):
                self.repo.logout()
        except Exception:
            pass
        self.user = None; self.repo = None; self.poller = None
        self.rebuild()

    # ------------------------------------------------------------ المزامنة والانقطاع
    def on_remote_changes(self, changes):
        self.dispatch_ui(lambda: self._on_remote_changes_ui(changes))

    def _on_remote_changes_ui(self, changes):
        from ..core.sync import describe
        self.last_change = changes[-1]["id"]
        self.local_notes.append(f"تم تحديث البيانات من جهاز آخر ({len(changes)} تغيير)")
        self.local_notes = self.local_notes[-20:]
        try:
            self.toast(i18n.t("sync.changed"))
            if self.view not in ("contract_wizard",):      # لا نقطع معالجاً قيد الإدخال
                self.rebuild()
        except Exception:
            pass

    def go_offline(self):
        self.dispatch_ui(self._go_offline_ui)

    def _go_offline_ui(self):
        if self.offline_flag:
            return
        self.offline_flag = True
        try:
            self.rebuild()
        except Exception:
            pass
        threading.Thread(target=self._retry_loop, daemon=True).start()

    def _retry_loop(self):
        import time
        while self.offline_flag and self.user:
            time.sleep(5)
            if self.retry_online(silent=True):
                break

    def retry_online(self, silent=False):
        try:
            self.repo.ping() if hasattr(self.repo, "ping") else self.repo.count("settings")
            self.dispatch_ui(self._retry_online_ui)
            return True
        except Exception:
            if not silent:
                self.toast("ما زال الاتصال مقطوعاً", True)
            return False

    def _retry_online_ui(self):
        self.offline_flag = False
        self.rebuild()

    # ------------------------------------------------------------ الترخيص والإشعارات المركزية
    def setup_license(self):
        pub = config.LICENSE_PUBLIC_KEY
        if not pub:
            self.license_state = None      # وضع التطوير: لا ترخيص (لم يُضبط المفتاح العام)
            self.lic = None
            return
        mode = self.cfg["mode"]
        self.lic = licensing.LicenseClient(config.LICENSE_URL, pub, os.path.join(config.data_dir(), "license.json"), mode=mode)
        self.license_state = self.lic.state()

        def bg():
            try:
                self.license_state = self.lic.refresh()
                self.ann_client = AnnouncementClient(config.LICENSE_URL, pub, {"device_id": self.lic.device_id, "mode": mode, "platform": config.platform_name(),
                                                                                "version": config.APP_VERSION, "lang": i18n.language()})
                self.announcements = self.ann_client.fetch()
                self.dispatch_ui(self.rebuild)
            except Exception as e:
                self.log_error(e)
        threading.Thread(target=bg, daemon=True).start()

    def activate_license(self, key):
        if not self.lic:
            raise AppError("خادم الترخيص غير مضبوط (CM_LICENSE_PUBKEY)")
        self.license_state = self.lic.activate(key)
        if not self.license_state.usable:
            raise AppError(self.license_state.message or "تعذر التفعيل")
        self.toast("تم التفعيل")

    def check_update(self):
        self.toast(f"الإصدار الحالي {config.APP_VERSION}. فحص التحديثات التلقائي غير مُنجَز بعد.")

    # ------------------------------------------------------------ أدوات مساعدة (طباعة/مشاركة/تصدير)
    def _voucher_html(self, v):
        cur = self.cur[v["currency_id"]]
        from ..core.money import fmt, amount_in_words_ar, D
        words = amount_in_words_ar(int(D(v["amount"])))
        return f"""<!doctype html><html dir="rtl" lang="ar"><meta charset="utf-8"><title>{v['no']}</title>
<body style="font-family:Tahoma,Arial;max-width:560px;margin:24px auto;border:1px solid #ccc;padding:24px;border-radius:12px">
<h2>{self.company or '[اسم الشركة]'}</h2><h3>{'سند قبض' if v['kind'] in ('receipt','deposit_in','opening') else 'سند صرف'} — {v['no']}</h3>
<p>التاريخ: {v['vdate']}</p><p>البيان: {v['description'] or ''}</p>
<p style="font-size:28px;font-weight:bold">{fmt(v['amount'], int(cur['decimals']))} {cur['symbol']}</p>
<p>فقط {words} لا غير.</p><p>توقيع المستلم: ____________</p>
<script>window.onload=()=>window.print()</script></body></html>"""

    def print_voucher(self, v):
        d = os.path.join(config.data_dir(), "exports"); os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"{v['no']}.html")
        open(p, "w", encoding="utf-8").write(self._voucher_html(v))
        webbrowser.open("file://" + p.replace("\\", "/"))

    def save_voucher_pdf(self, v):
        self.print_voucher(v); self.toast("في نافذة الطباعة اختر «حفظ كـ PDF»")

    def whatsapp_voucher(self, v, tenant):
        from urllib.parse import quote
        phone = "".join(ch for ch in ((tenant or {}).get("phone") or "") if ch.isdigit())
        cur = self.cur[v["currency_id"]]
        txt = f"{self.company}: سند {v['no']} بمبلغ {v['amount']} {cur['symbol']} بتاريخ {v['vdate']}"
        webbrowser.open(f"https://wa.me/{phone}?text={quote(txt)}")

    def whatsapp_reminder(self, tenant, owed):
        from urllib.parse import quote
        phone = "".join(ch for ch in (tenant.get("phone") or "") if ch.isdigit())
        txt = f"السيد {tenant['name']}، نذكّركم بوجود مبلغ مستحق قدره {common.money(self, owed)}. مع الشكر."
        webbrowser.open(f"https://wa.me/{phone}?text={quote(txt)}")

    def export_excel(self, name):
        """يصدّر الجداول الأساسية إلى CSV (utf-8-sig) يفتحه Excel مباشرة."""
        d = os.path.join(config.data_dir(), "exports"); os.makedirs(d, exist_ok=True)
        for t in ("units", "tenants", "contracts", "installments", "vouchers"):
            rows = self.repo.select(t, order="id")
            if not rows:
                continue
            with open(os.path.join(d, f"{t}.csv"), "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        self.toast(f"تم التصدير إلى {d}")

    def export_error_log(self):
        p = os.path.join(config.data_dir(), "errors.log")
        self.toast(f"سجل الأخطاء: {p}" if os.path.exists(p) else "لا أخطاء مسجّلة")

    def pick_logo(self):
        try:
            fp = ft.FilePicker(on_result=lambda r: self._logo_done(r))
            self.raw.overlay.append(fp); self.raw.update(); fp.pick_files(allowed_extensions=["png", "svg", "jpg"])
        except Exception:
            self.toast(f"ضع الشعار يدوياً باسم logo.png في {config.data_dir()}", True)

    def _logo_done(self, r):
        if r.files:
            import shutil
            shutil.copy(r.files[0].path, os.path.join(config.data_dir(), "logo.png")); self.toast("تم رفع الشعار")
