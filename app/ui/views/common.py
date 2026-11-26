from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
import flet as ft
from .. import kit
from ..tokens import c
from ...core.money import fmt, D

MONTHS = ["كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول",
          "تشرين الثاني", "كانون الأول"]
DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
UNIT_STATUS = {"vacant": ("شاغرة", "ok"), "rented": ("مؤجرة", "info"), "maintenance": ("صيانة", "warn"),
               "reserved": ("محجوزة", "muted")}
CONTRACT_STATUS = {"draft": ("مسودة", "muted"), "active": ("ساري", "ok"), "ended": ("منتهٍ", "muted"),
                   "terminated": ("مُخلى/مفسوخ", "danger"), "evacuated": ("مُخلى", "muted")}
RENT_KIND = {"month": "شهري", "day": "يومي", "night": "بالليلة", "hour": "بالساعة"}
PRIORITY = {"high": ("عاجلة", "danger"), "normal": ("عادية", "info"), "low": ("منخفضة", "muted")}


def today_label() -> str:
    d = date.today()
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def money(app, amount, cur_id=None) -> str:
    cur = app.cur.get(cur_id) or app.pref
    return f"{fmt(amount, int(cur['decimals']))} {cur['symbol']}"


def status_badge(table: dict, key):
    label, kind = table.get(key, (str(key), "muted"))
    return kit.badge(label, kind)


def days_left(end: str) -> int:
    try:
        return (datetime.strptime(end[:10], "%Y-%m-%d").date() - date.today()).days
    except Exception:
        return 0


def empty_state(app, msg="لا توجد بيانات بعد"):
    return kit.card(ft.Column([kit.text(msg, 16, "bold"), kit.muted("يمكنك إضافة البيانات يدوياً من الأزرار المتاحة.")],
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    padding=32)


def open_dialog(app, title, body, actions):
    dlg = ft.AlertDialog(modal=True, title=kit.text(title, 18, "bold"), content=body, actions=actions,
                         shape=ft.RoundedRectangleBorder(radius=14))
    app.page.open(dlg)
    return dlg


def close_dialog(app, dlg):
    app.page.close(dlg)


def guard(app, fn):
    """يلتقط الأخطاء المفهومة ويعرضها بدل انهيار الشاشة."""
    from ...data.errors import AppError
    try:
        return fn()
    except AppError as e:
        app.toast(str(e), True)
    except Exception as e:      # خطأ غير متوقع: يُعرض ويُسجَّل
        app.toast(f"خطأ: {e}", True)
        app.log_error(e)
