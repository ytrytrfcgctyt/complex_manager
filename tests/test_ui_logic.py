"""يشغّل كل شاشة على بيانات تجريبية (flet محاكى) ليكشف أخطاء الربط مع الخدمات."""
import os, sys, tempfile
import pytest
sys.path.insert(0, os.path.dirname(__file__))
import flet_stub
flet_stub.install()
from app.data.sqlite_backend import SqliteRepository
from app.core import seed, demo
from app.ui import app as appmod


class FakePage:
    width = 1280; platform = "windows"; rtl = False; controls = []; overlay = []
    def add(self, *a): self.controls.extend(a)
    def update(self): pass
    def open(self, c): pass
    def close(self, c): pass


@pytest.fixture()
def A(tmp_path, monkeypatch):
    monkeypatch.setenv("CM_DATA", str(tmp_path))
    from app import config
    pg = FakePage()
    app = appmod.App.__new__(appmod.App)
    app.page = appmod.PageProxy(pg); app.raw = pg
    app.cfg = {"mode": "local", "configured": True, "lang": "ar", "theme_mode": "color", "brand": "#0B6B63"}
    app.state = {}; app.user = None; app.params = {}; app.view = "dashboard"; app.announcements = []; app.local_notes = []
    app.last_change = 0; app.company = "ش"; app.poller = None; app.offline_flag = False; app.license_state = None; app.lic = None
    app.repo = SqliteRepository(str(tmp_path / "t.db")); app.repo.init_schema(); seed.seed_defaults(app.repo)
    demo.load_demo(app.repo)
    app.user = {"id": None, "username": "local", "role": "admin"}
    app.after_login()
    app.toasts = []
    app.toast = lambda m, e=False: app.toasts.append((m, e))
    return app


ALL = ["dashboard", "units", "calendar", "contracts", "tenants", "contract_wizard", "finance", "voucher", "payroll", "reports", "maintenance",
       "owners", "notifications", "settings", "m_dashboard", "m_units", "m_contracts", "m_finance", "m_collect", "m_more"]


@pytest.mark.parametrize("view", ALL)
def test_view_builds(A, view):
    A.view = view
    A.VIEWS = appmod.VIEWS
    ctl = appmod.VIEWS[view](A)
    assert ctl is not None


@pytest.mark.parametrize("tab", range(6))
def test_settings_tabs(A, tab):
    A.state["settings"] = {"tab": tab}
    assert appmod.VIEWS["settings"](A) is not None


@pytest.mark.parametrize("tab", range(5))
def test_report_tabs(A, tab):
    A.state["rep"] = {"tab": tab, "tenant": 1}
    assert appmod.VIEWS["reports"](A) is not None


def test_wizard_all_steps(A):
    w = {"step": 3, "unit": None, "tenant": None, "kind": None, "start": "2026-11-21", "qty": "12", "price": "500000", "cur": str(A.pref["id"]),
         "tax": "5", "service": "50000", "deposit": "500000", "grace": "5", "late": False}
    vacant = [u for u in A.repo.select("units") if u["status"] == "vacant"][0]
    w.update(unit=str(vacant["id"]), tenant="1", kind="month")
    A.state["wiz"] = w
    assert appmod.VIEWS["contract_wizard"](A) is not None
    for s in (0, 1, 2):
        w["step"] = s
        assert appmod.VIEWS["contract_wizard"](A) is not None


@pytest.mark.parametrize("view", ALL)
def test_empty_db_views(tmp_path, monkeypatch, view):
    monkeypatch.setenv("CM_DATA", str(tmp_path))
    pg = FakePage()
    app = appmod.App.__new__(appmod.App)
    app.page = appmod.PageProxy(pg); app.raw = pg
    app.cfg = {"mode": "local", "configured": True, "lang": "ar"}
    app.state = {}; app.params = {}; app.announcements = []; app.local_notes = []; app.last_change = 0; app.company = ""
    app.poller = None; app.license_state = None; app.lic = None
    app.repo = SqliteRepository(str(tmp_path / "e.db")); app.repo.init_schema(); seed.seed_defaults(app.repo)
    app.user = {"id": None, "role": "admin"}; app.after_login()
    app.toast = lambda *a, **k: None
    assert appmod.VIEWS[view](app) is not None


# ---------------------------------------------------------------- تشغيل معالجات الأزرار فعلياً
def walk(ctl):
    yield ctl
    for ch in list(getattr(ctl, "_a", ())) + [v for k, v in ctl.__dict__.items() if k in ("content", "controls", "actions")]:
        items = ch if isinstance(ch, (list, tuple)) else [ch]
        for it in items:
            if hasattr(it, "__dict__") and hasattr(it, "_a"):
                yield from walk(it)


def fields(dlg):
    return [x for x in walk(dlg.content) if type(x).__name__ in ("TextField", "Dropdown")]


class Cap(FakePage):
    def __init__(self): self.dialogs = []
    def open(self, c): self.dialogs.append(c)


def press_last(dlg):
    btns = [b for b in dlg.actions if hasattr(b, "on_click") and b.on_click]
    btns[-1].on_click(None)


def test_receipt_and_payment_flow(A):
    from app.ui.views import money_views as MV
    A.page = appmod.PageProxy(Cap())
    before = A.repo.count("vouchers")
    MV._voucher_dialog(A, "payment")
    dlg = A.page.__dict__["_p"].dialogs[-1]
    fs = fields(dlg)
    amt = [f for f in fs if getattr(f, "label", "") == "المبلغ"][0]; amt.value = "1000"
    press_last(dlg)
    assert A.repo.count("vouchers") == before + 1, A.toasts
    MV._voucher_dialog(A, "receipt")
    dlg = A.page.__dict__["_p"].dialogs[-1]
    fs = fields(dlg)
    amt = [f for f in fs if getattr(f, "label", "") == "المبلغ"][0]; amt.value = "5000"
    press_last(dlg)
    assert A.repo.count("vouchers") == before + 2, A.toasts


def test_evacuate_and_renew(A):
    from app.ui.views import core_views as CV
    A.page = appmod.PageProxy(Cap())
    x = A.repo.select("contracts", {"status": "active"})[0]
    CV._renew_dialog(A, x); dlg = A.page.__dict__["_p"].dialogs[-1]; press_last(dlg)
    assert A.repo.count("contracts") == 10, A.toasts
    CV._evacuate_dialog(A, x); dlg = A.page.__dict__["_p"].dialogs[-1]; press_last(dlg)
    assert A.repo.get("contracts", x["id"])["status"] == "terminated", A.toasts


def test_payroll_owner_maint(A):
    from app.ui.views import money_views as MV
    month = __import__("datetime").date.today().strftime("%Y-%m")
    A.pr.prepare(month); assert A.repo.count("payroll_lines") == 3
    out = A.pr.approve_run(month, None, "admin"); assert len(out) == 3
    m = A.repo.select("maintenance")[0]
    MV._advance(A, m, "in_progress"); MV._advance(A, A.repo.get("maintenance", m["id"]), "done")
    assert A.repo.get("maintenance", m["id"])["status"] == "done", A.toasts
    assert MV.owners(A) is not None and MV.payroll(A) is not None


def test_wizard_save_activates(A):
    from app.ui.views import contract_wizard as W
    vacant = [u for u in A.repo.select("units") if u["status"] == "vacant"][0]
    A.state["wiz"] = {"step": 3, "unit": str(vacant["id"]), "tenant": "1", "kind": "month", "start": "2026-11-21", "qty": "6", "price": "500000",
                      "cur": str(A.pref["id"]), "tax": "5", "service": "50000", "deposit": "500000", "grace": "5", "late": False}
    ctl = W.contract_wizard(A)
    nxt = [b for b in walk(ctl) if type(b).__name__ == "FilledButton"][-1]
    n = A.repo.count("contracts"); nxt.on_click(None)
    assert A.repo.count("contracts") == n + 1, A.toasts
    assert A.repo.select("contracts", order="id desc", limit=1)[0]["status"] == "active"
