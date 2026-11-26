"""مكوّنات الواجهة المشتركة: بطاقة، جدول، شارة، حقل، زر، تبويبات، ترويسة. كلها تقرأ tokens فقط."""
from __future__ import annotations
import flet as ft
from . import tokens as T
from .tokens import c


def _border(w=1, col=None):
    col = col or c("line")
    try:
        return ft.border.all(w, col)
    except Exception:
        return ft.Border.all(w, col)


def _pad(h=0, v=0):
    try:
        return ft.padding.symmetric(horizontal=h, vertical=v)
    except Exception:
        return ft.Padding.symmetric(horizontal=h, vertical=v)


def text(s, size=14, weight=None, color=None, **kw):
    return ft.Text(str(s), size=size, weight=ft.FontWeight.BOLD if weight == "bold" else (ft.FontWeight.W_500 if weight == "mid" else None),
                   color=color or c("text"), **kw)


def muted(s, size=13, **kw):
    col = kw.pop("color", c("muted"))
    return text(s, size, color=col, **kw)


def card(content, padding=16, expand=False, width=None, bgcolor=None):
    return ft.Container(content, bgcolor=bgcolor or c("card"), border=_border(), border_radius=14,
                        padding=padding, expand=expand, width=width)


def section(title, body, action=None):
    head = ft.Row([text(title, 17, "bold"), action or ft.Container()], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
    return card(ft.Column([head, body], spacing=12))


def kpi(label, value, note="", note_color=None, width=None):
    return ft.Container(ft.Column([muted(label, 14), text(value, 26, "bold"),
                                   text(note, 13, color=note_color or c("muted"))], spacing=6),
                        bgcolor=c("card"), border=_border(), border_radius=14, padding=18, expand=True if not width else False,
                        width=width)


def badge(label, kind="ok"):
    fg, bg = {"ok": (c("ok"), c("ok_bg")), "warn": (c("warn"), c("warn_bg")), "danger": (c("danger"), c("danger_bg")),
              "info": (c("info"), c("info_bg")), "muted": (c("muted"), c("chip"))}[kind]
    return ft.Container(text(label, 12, "mid", color=fg), bgcolor=bg, border_radius=999, padding=_pad(10, 3))


def button(label, on_click=None, kind="primary", icon=None, disabled=False):
    if kind == "primary":
        return ft.FilledButton(label, on_click=on_click, icon=icon, disabled=disabled,
                               style=ft.ButtonStyle(bgcolor=c("primary"), color=c("on_primary"),
                                                    shape=ft.RoundedRectangleBorder(radius=10),
                                                    padding=_pad(18, 14)))
    if kind == "danger":
        return ft.OutlinedButton(label, on_click=on_click, icon=icon, disabled=disabled,
                                 style=ft.ButtonStyle(color=c("danger"), shape=ft.RoundedRectangleBorder(radius=10),
                                                      padding=_pad(18, 14)))
    return ft.OutlinedButton(label, on_click=on_click, icon=icon, disabled=disabled,
                             style=ft.ButtonStyle(color=c("text"), shape=ft.RoundedRectangleBorder(radius=10),
                                                  padding=_pad(18, 14)))


def field(label, value="", on_change=None, password=False, width=None, expand=False, multiline=False,
          keyboard=None, read_only=False, hint=None):
    return ft.TextField(label=label, value=str(value) if value is not None else "", on_change=on_change,
                        password=password, can_reveal_password=password, width=width, expand=expand,
                        border_radius=10, border_color=c("border"), text_size=14, dense=True,
                        multiline=multiline, min_lines=2 if multiline else None, read_only=read_only,
                        hint_text=hint, color=c("text"))


def dropdown(label, options, value=None, on_change=None, width=None, expand=False):
    """options: [(key, label)]"""
    d = ft.Dropdown(label=label, value=str(value) if value is not None else None, width=width, expand=expand,
                    options=[ft.dropdown.Option(str(k), v) for k, v in options], border_radius=10,
                    border_color=c("border"), text_size=14, dense=True)
    if on_change:
        d.on_change = on_change
    return d


def tabs(labels, active, on_pick):
    """أزرار حبّة (chips) كما في التصميم؛ on_pick(index)."""
    chips = []
    for i, lb in enumerate(labels):
        on = i == active
        chips.append(ft.Container(text(lb, 14, color=c("on_primary") if on else c("text")),
                                  bgcolor=c("primary") if on else c("card"),
                                  border=_border(1, c("primary") if on else c("border")),
                                  border_radius=999, padding=_pad(16, 9), ink=True,
                                  on_click=(lambda e, i=i: on_pick(i))))
    return ft.Row(chips, wrap=True, spacing=8, run_spacing=8)


def table(columns, rows, empty="لا توجد بيانات", on_row=None, col_widths=None, bordered=False):
    """columns: [str]; rows: [[str|Control]]. جدول خفيف بصفوف قابلة للنقر."""
    if not rows:
        empty_view = ft.Container(muted(empty), padding=24, alignment=ft.alignment.center)
        if bordered:
            return ft.Container(empty_view, border=_border(), border_radius=12, bgcolor=c("card"))
        return empty_view
    n = len(columns)
    # Flet's Row expansion is flex based and expects integer weights. Normalize
    # decimal ratios (for example 1.3 / 0.8) once so header and body share the
    # exact same column geometry.
    raw_widths = col_widths or [1] * n
    widths = [max(1, round(float(weight) * 100)) for weight in raw_widths]
    if bordered:
        side = ft.BorderSide(1, c("line"))
        head = ft.Container(
            ft.Row([ft.Container(text(col, 13, "bold"), expand=w, padding=_pad(10, 10),
                                 border=ft.border.only(right=side)) for col, w in zip(columns, widths)], spacing=0),
            bgcolor=c("chip"), border=ft.border.only(bottom=ft.BorderSide(1.5, c("border"))))
        body = []
        for index, row_data in enumerate(rows):
            cells = [ft.Container(v if isinstance(v, ft.Control) else text(v, 14), expand=w,
                                  padding=_pad(10, 10), border=ft.border.only(right=side))
                     for v, w in zip(row_data, widths)]
            body.append(ft.Container(
                ft.Row(cells, spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=c("card") if index % 2 == 0 else c("bg"),
                border=ft.border.only(bottom=side), ink=bool(on_row),
                on_click=(lambda e, r=row_data: on_row(r)) if on_row else None))
        return ft.Container(ft.Column([head, *body], spacing=0,
                                      horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                            border=_border(), border_radius=12,
                            clip_behavior=ft.ClipBehavior.ANTI_ALIAS, bgcolor=c("card"))
    head = ft.Row([ft.Container(muted(col, 13), expand=w) for col, w in zip(columns, widths)], spacing=8)
    body = [head, ft.Divider(height=1, color=c("line"))]
    for r in rows:
        cells = []
        for v, w in zip(r, widths):
            cells.append(ft.Container(v if isinstance(v, ft.Control) else text(v, 14), expand=w))
        row = ft.Container(ft.Row(cells, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                           padding=_pad(0, 10), ink=bool(on_row),
                           on_click=(lambda e, r=r: on_row(r)) if on_row else None)
        body += [row, ft.Divider(height=1, color=c("line"))]
    return ft.Column(body, spacing=0)


def header(title, subtitle="", actions=None):
    left = ft.Column([text(title, 24, "bold"), muted(subtitle, 14)] if subtitle else [text(title, 24, "bold")], spacing=2)
    return ft.Row([left, ft.Row(actions or [], spacing=8, wrap=True)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                  wrap=True, run_spacing=10)


def info_box(msg, kind="info"):
    fg, bg = {"info": (c("info"), c("info_bg")), "warn": (c("warn"), c("warn_bg")),
              "ok": (c("ok"), c("ok_bg")), "danger": (c("danger"), c("danger_bg"))}[kind]
    return ft.Container(text(msg, 13, color=fg), bgcolor=bg, border_radius=10, padding=12)


def progress(value, color=None):
    return ft.ProgressBar(value=max(0, min(1, value)), color=color or c("accent"), bgcolor=c("chip"), height=6)


def kv(label, value, bold=False):
    return ft.Row([muted(label, 14), text(value, 14, "bold" if bold else None)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)


def page_body(controls):
    return ft.Column(controls, spacing=18, scroll=ft.ScrollMode.AUTO, expand=True)
