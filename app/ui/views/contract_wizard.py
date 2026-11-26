"""معالج عقد إيجار جديد: الوحدة والمستأجر ← المدة ← الشروط والأسعار ← المراجعة والاعتماد."""
from __future__ import annotations
from datetime import date
from decimal import Decimal
import json
import flet as ft
from .. import kit
from ..tokens import c
from .common import *
from ...core.money import D, fmt
from ...core import contracts as C
from ...core.inventory import InventoryService
from ...core.unit_numbers import available_unit_numbers, parse_unit_numbers

STEPS = ["الوحدة والمستأجر", "المدة", "الشروط والأسعار", "المراجعة والاعتماد"]
DUR_LABEL = {"month": "المدة (أشهر)", "day": "المدة (أيام)", "night": "المدة (ليالٍ)", "hour": "المدة (ساعات)"}


def contract_wizard(app, **_):
    w = app.state.setdefault("wiz", {"step": 0, "unit": None, "tenant": None, "kind": None, "start": date.today().isoformat(),
                                     "qty": "12", "price": None, "cur": None, "tax": None, "service": "0", "deposit": None,
                                     "grace": None, "late": False, "unit_count": "1"})
    w.setdefault("unit_count", "1")
    w.setdefault("unit_numbers", [])
    repo = app.repo
    inventory = InventoryService(repo)
    unit_snapshot = inventory.snapshot()
    units_ = [u for u in repo.select("units") if unit_snapshot[u["id"]]["vacant"] > 0]
    tenants_ = repo.select("tenants", order="name")
    if not units_:
        return kit.page_body([
            kit.header("\u0639\u0642\u062f \u0625\u064a\u062c\u0627\u0631 \u062c\u062f\u064a\u062f", "\u0623\u0643\u0645\u0644 \u0627\u0644\u0628\u064a\u0627\u0646\u0627\u062a \u0639\u0644\u0649 \u0623\u0631\u0628\u0639 \u062e\u0637\u0648\u0627\u062a"),
            kit.card(ft.Column([ft.Container(ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=32, color=c("primary")),
                                             bgcolor=c("ok_bg"), border_radius=14, padding=14),
                                kit.text("\u0644\u0627 \u062a\u0648\u062c\u062f \u0648\u062d\u062f\u0627\u062a \u0645\u062a\u0627\u062d\u0629 \u062d\u0627\u0644\u064a\u0627\u064b \u0644\u0644\u062a\u0623\u062c\u064a\u0631.", 17, "bold"),
                                kit.button("\u0625\u062f\u0627\u0631\u0629 \u0627\u0644\u0648\u062d\u062f\u0627\u062a", lambda e: app.go("units"), "primary")],
                               horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14), padding=30),
        ])
    unit = repo.get("units", int(w["unit"])) if w["unit"] else None
    buildings = repo.select("buildings", order="name")
    unit_types = repo.select("unit_types", order="name")
    unit_groups = repo.select("unit_groups", order="name")
    base_unit = unit if unit and unit in units_ else units_[0]

    def choose_filter(key, valid_values, fallback=None):
        ordered = [str(value) for value in valid_values]
        valid = set(ordered)
        selected = str(w.get(key) or "")
        if selected not in valid:
            selected = str(fallback) if fallback is not None and str(fallback) in valid else (ordered[0] if ordered else "")
            w[key] = selected
        return selected

    building_values = list(dict.fromkeys(u["building_id"] for u in units_))
    building_id = choose_filter("building_id", building_values, base_unit["building_id"])
    building_units = [u for u in units_ if str(u["building_id"]) == building_id]
    type_values = list(dict.fromkeys(str(u["type_id"]) for u in building_units if u["type_id"] is not None)) + [""]
    type_id = choose_filter("type_id", type_values, str(base_unit["type_id"]) if base_unit["type_id"] is not None else "")
    typed_units = [u for u in building_units if str(u["type_id"] or "") == type_id]
    group_values = list(dict.fromkeys(u["group_id"] for u in typed_units if u["group_id"] is not None))
    group_id = choose_filter("group_id", [str(value) for value in group_values] + [""],
                             str(base_unit["group_id"]) if base_unit["group_id"] is not None else "")
    filtered_units = [u for u in typed_units if str(u["group_id"] or "") == group_id]
    if not filtered_units:
        filtered_units = typed_units or building_units
    if not w.get("unit") or not any(str(u["id"]) == str(w["unit"]) for u in filtered_units):
        w["unit"] = str(filtered_units[0]["id"])
    unit = repo.get("units", int(w["unit"]))
    available_numbers = available_unit_numbers(repo, unit["id"], unit.get("quantity", 1), unit_snapshot[unit["id"]])
    w["unit_numbers"] = sorted(n for n in parse_unit_numbers(w.get("unit_numbers")) if n in available_numbers)
    w["unit_count"] = str(len(w["unit_numbers"]))

    def set_filter(key):
        def update(e):
            w[key] = e.control.value or ""
            w["unit"] = None
            w["price"] = None
            w["unit_numbers"] = []
            w["unit_count"] = "0"
            app.refresh()
        return update

    start_picker_value = date.fromisoformat(w["start"])

    def pick_start_date(e):
        value = e.control.value
        if value:
            w["start"] = value.date().isoformat() if hasattr(value, "date") else value.isoformat()
            app.refresh()

    start_picker = ft.DatePicker(value=start_picker_value, current_date=start_picker_value,
                                 first_date=date(1900, 1, 1), last_date=date(2100, 12, 31),
                                 help_text="\u0627\u062e\u062a\u0631 \u062a\u0627\u0631\u064a\u062e \u0628\u062f\u0627\u064a\u0629 \u0627\u0644\u0639\u0642\u062f",
                                 date_picker_entry_mode=ft.DatePickerEntryMode.CALENDAR,
                                 switch_to_input_icon="", on_change=pick_start_date)

    def add_tenant(e):
        fields = {
            "name": kit.field("\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062a\u0623\u062c\u0631"),
            "phone": kit.field("\u0631\u0642\u0645 \u0627\u0644\u0647\u0627\u062a\u0641"),
            "national_id": kit.field("\u0631\u0642\u0645 \u0627\u0644\u0647\u0648\u064a\u0629"),
            "guarantor": kit.field("\u0627\u0633\u0645 \u0627\u0644\u0643\u0641\u064a\u0644"),
            "guarantor_phone": kit.field("\u0647\u0627\u062a\u0641 \u0627\u0644\u0643\u0641\u064a\u0644"),
            "address": kit.field("\u0627\u0644\u0639\u0646\u0648\u0627\u0646", multiline=True),
        }

        def save_tenant(event):
            def work():
                data = {key: field.value.strip() for key, field in fields.items()}
                if not data["name"]:
                    raise ValueError("\u0627\u0633\u0645 \u0627\u0644\u0645\u0633\u062a\u0623\u062c\u0631 \u0645\u0637\u0644\u0648\u0628")
                tenant_id = repo.insert("tenants", data)
                w["tenant"] = str(tenant_id)
                app.page.close(dialog)
                app.refresh()
            guard(app, work)

        dialog = open_dialog(app, "\u0625\u0636\u0627\u0641\u0629 \u0645\u0633\u062a\u0623\u062c\u0631 \u0644\u0644\u0639\u0642\u062f",
                             ft.Container(ft.Column([ft.Row([fields["name"], fields["phone"]], spacing=10),
                                                    ft.Row([fields["national_id"], fields["guarantor"]], spacing=10),
                                                    ft.Row([fields["guarantor_phone"], fields["address"]], spacing=10)],
                                                   tight=True, spacing=10), width=620),
                             [kit.button("\u0625\u0644\u063a\u0627\u0621", lambda event: app.page.close(dialog), "secondary"),
                              kit.button("\u062d\u0641\u0638 \u0648\u0627\u062e\u062a\u064a\u0627\u0631", save_tenant)])

    def stepper():
        items = []
        for i, label in enumerate(STEPS):
            current, completed = i == w["step"], i < w["step"]
            marker = "\u2713" if completed else f"{i + 1:02}"
            items.append(ft.Container(
                ft.Row([
                    ft.Container(kit.text(marker, 12, "bold", color=c("on_primary") if (current or completed) else c("muted")),
                                 width=34, height=34, border_radius=17, alignment=ft.alignment.center,
                                 bgcolor=c("primary") if (current or completed) else c("chip")),
                    ft.Column([kit.text(label, 12, "bold" if current else None),
                               kit.muted("\u0645\u0643\u062a\u0645\u0644\u0629" if completed else "\u0627\u0644\u0622\u0646" if current else "")], spacing=3)
                ], spacing=10),
                bgcolor=c("card") if current else c("bg"),
                border=ft.border.all(1.5 if current else 1, c("primary") if current else c("line")),
                border_radius=15, padding=10, height=58, width=250))
        return ft.Column([ft.Row(items, spacing=10, wrap=True, run_spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                          kit.progress((w["step"] + 1) / len(STEPS), c("primary"))], spacing=12)

    def set_(k):
        def update(e):
            w[k] = e.control.value
            if k in ("unit", "unit_count"):
                w["price"] = None
            if k == "unit":
                w["unit_numbers"] = []
                w["unit_count"] = "0"
                app.refresh()
        return update

    def toggle_unit_number(number, selected):
        numbers = set(parse_unit_numbers(w.get("unit_numbers")))
        if selected:
            numbers.add(number)
        else:
            numbers.discard(number)
        w["unit_numbers"] = sorted(numbers)
        w["unit_count"] = str(len(numbers))
        w["price"] = None
        app.refresh()

    def need(cond, msg):
        if not cond:
            raise ValueError(msg)

    def nxt(e):
        def work():
            if w["step"] == 0:
                need(w["unit"] and w["tenant"], "اختر الوحدة والمستأجر")
                u = repo.get("units", int(w["unit"]))
                unit_count = int(w["unit_count"] or 0)
                need(unit_count == len(w["unit_numbers"]) and unit_count > 0,
                     "اختر رقمًا لكل وحدة تريد تأجيرها")
                need(1 <= unit_count <= inventory.available(u["id"]),
                     f"العدد يجب أن يكون بين 1 و {inventory.available(u['id'])}")
                g = repo.get("unit_groups", u["group_id"]) if u["group_id"] else None
                w["kind"] = w["kind"] or u["rent_kind"]
                col = {"month": "price_month", "day": "price_day", "night": "price_night", "hour": "price_hour"}[w["kind"]]
                unit_price = u["price"] if u["price"] and D(u["price"]) > 0 else (g[col] if g else 0)
                w["price"] = w["price"] or str(D(unit_price) * unit_count)
                w["cur"] = w["cur"] or str(u["currency_id"] or app.pref["id"])
                w["tax"] = w["tax"] if w["tax"] is not None else str((repo.select("taxes", {"active": True}, limit=1) or [{"pct": 0}])[0]["pct"])
                w["deposit"] = w["deposit"] if w["deposit"] is not None else str(w["price"])
                w["grace"] = w["grace"] if w["grace"] is not None else repo.select("settings", {"k": "default_grace_days"})[0]["v"]
            if w["step"] == 1:
                need(int(w["qty"] or 0) > 0, "المدة مطلوبة")
            if w["step"] == 3:
                save(True); return
            w["step"] += 1; app.refresh()
        guard(app, work)

    def data():
        return {"unit_id": int(w["unit"]), "tenant_id": int(w["tenant"]), "start_date": w["start"], "rent_kind": w["kind"],
                "qty": int(w["qty"]), "unit_count": len(w["unit_numbers"]),
                "unit_numbers": json.dumps(sorted(w["unit_numbers"])),
                "price": D(w["price"]), "currency_id": int(w["cur"]), "tax_pct": D(w["tax"] or 0),
                "service_fee": D(w["service"] or 0), "service_kind": "month" if w["kind"] == "month" else "per_contract",
                "deposit": D(w["deposit"] or 0), "grace_days": int(w["grace"] or 0), "late_fee_enabled": bool(w["late"])}

    def save(activate):
        def work():
            cid = app.cs.create(data(), role=app.role)
            if activate:
                app.cs.activate(cid)
                if D(w["deposit"] or 0) > 0:
                    app.fin.receive_deposit(D(w["deposit"]), int(w["cur"]), app.uid, cid, role=app.role)
            app.state.pop("wiz", None)
            app.toast("تم اعتماد العقد" if activate else "تم حفظ المسودة"); app.go("contracts")
        guard(app, work)

    # ---------------- محتوى الخطوات
    if w["step"] == 0:
        building_options = [(b["id"], b["name"]) for b in buildings if b["id"] in building_values]
        type_options = [("", "\u063a\u064a\u0631 \u0645\u0635\u0646\u0641")]
        type_options += [(t["id"], t["name"]) for t in unit_types if str(t["id"]) in type_values]
        group_options = [("", "\u0628\u062f\u0648\u0646 \u0641\u0626\u0629")] + [(g["id"], g["name"]) for g in unit_groups if str(g["id"]) in group_values]
        unit_options = [(u["id"], f"{u['code']} \u00b7 \u0645\u062a\u0627\u062d {unit_snapshot[u['id']]['vacant']}") for u in filtered_units]
        number_picker = ft.Container(
            ft.Column([ft.Row([ft.Checkbox(label=str(number), value=number in w["unit_numbers"],
                                           on_change=lambda e, number=number: toggle_unit_number(number, e.control.value))
                               for number in available_numbers], wrap=True, spacing=8, run_spacing=4)]
                       if available_numbers else [kit.muted("لا توجد أرقام متاحة في هذه الفئة")],
                      scroll=ft.ScrollMode.AUTO, spacing=4),
            height=132, padding=10, border=ft.border.all(1, c("line")), border_radius=12, bgcolor=c("bg"))
        tenant_picker = kit.dropdown("\u0627\u0644\u0645\u0633\u062a\u0623\u062c\u0631", [(t["id"], t["name"]) for t in tenants_], w["tenant"], set_("tenant"), expand=True) if tenants_ else kit.muted("\u0623\u0636\u0641 \u0627\u0644\u0645\u0633\u062a\u0623\u062c\u0631 \u0645\u0646 \u062e\u0644\u0627\u0644 \u0627\u0644\u0632\u0631 \u0627\u0644\u0645\u062c\u0627\u0648\u0631")
        body = ft.Column([
            kit.section("\u062a\u062d\u062f\u064a\u062f \u0627\u0644\u0639\u0642\u0627\u0631 \u0627\u0644\u0645\u0624\u062c\u0631", ft.Column([
                ft.Row([kit.dropdown("\u0627\u0644\u0628\u0646\u0627\u064a\u0629", building_options, building_id, set_filter("building_id"), expand=True),
                        kit.dropdown("\u0646\u0648\u0639 \u0627\u0644\u0648\u062d\u062f\u0629", type_options, type_id, set_filter("type_id"), expand=True)], spacing=12),
                ft.Row([kit.dropdown("\u0627\u0644\u0641\u0626\u0629", group_options, group_id, set_filter("group_id"), expand=True),
                        kit.dropdown("\u0631\u0645\u0632 \u0633\u062c\u0644 \u0627\u0644\u0648\u062d\u062f\u0629", unit_options, w["unit"], set_("unit"), expand=True)], spacing=12),
                kit.text("\u0627\u062e\u062a\u0631 \u0623\u0631\u0642\u0627\u0645 \u0627\u0644\u0648\u062d\u062f\u0627\u062a \u0627\u0644\u0645\u0624\u062c\u0631\u0629", 14, "bold"),
                number_picker,
                ft.Row([kit.kv("\u0639\u062f\u062f \u0627\u0644\u0648\u062d\u062f\u0627\u062a \u0627\u0644\u0645\u062d\u062f\u062f\u0629", str(len(w["unit_numbers"]))),
                        kit.kv("\u0627\u0644\u0645\u062a\u0627\u062d \u0644\u0644\u062a\u0623\u062c\u064a\u0631", f"{len(available_numbers)} \u0648\u062d\u062f\u0629")], spacing=18)
            ], spacing=14)),
            kit.section("\u0628\u064a\u0627\u0646\u0627\u062a \u0627\u0644\u0645\u0633\u062a\u0623\u062c\u0631", ft.Row([
                tenant_picker,
                kit.button("\u0645\u0633\u062a\u0623\u062c\u0631 \u062c\u062f\u064a\u062f", add_tenant, "secondary", ft.Icons.PERSON_ADD_ALT_1)
            ], spacing=10))
        ], spacing=14)
    elif w["step"] == 1:
        kinds = [(k, v) for k, v in RENT_KIND.items()]
        body = ft.Column([
            kit.info_box("\u062d\u062f\u062f \u0646\u0648\u0639 \u0627\u0644\u062a\u0623\u062c\u064a\u0631 \u0648\u0645\u062f\u062a\u0647 \u0648\u062a\u0627\u0631\u064a\u062e \u0628\u062f\u0627\u064a\u0629 \u0627\u0644\u0639\u0642\u062f.", "info"),
            kit.section("\u0645\u062f\u0629 \u0627\u0644\u0639\u0642\u062f", ft.Column([
                ft.Row([kit.dropdown("\u0646\u0648\u0639 \u0627\u0644\u062a\u0623\u062c\u064a\u0631", kinds, w["kind"], lambda e: (w.update(kind=e.control.value, price=None), app.refresh()), expand=True),
                        ft.Row([kit.field("\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0628\u062f\u0627\u064a\u0629", w["start"], read_only=True, expand=True),
                                ft.IconButton(ft.Icons.CALENDAR_MONTH, tooltip="\u0627\u062e\u062a\u0631 \u0627\u0644\u062a\u0627\u0631\u064a\u062e", on_click=lambda e: app.page.open(start_picker))], spacing=4, expand=True)], spacing=14),
                kit.field(DUR_LABEL[w["kind"]], w["qty"], set_("qty"), width=240)
            ], spacing=14))
        ], spacing=14)
    elif w["step"] == 2:
        body = ft.Column([
            kit.section("\u0627\u0644\u0642\u064a\u0645\u0629 \u0627\u0644\u0645\u0627\u0644\u064a\u0629", ft.Column([
                ft.Row([kit.field(f"\u0625\u062c\u0645\u0627\u0644\u064a \u0627\u0644\u0625\u064a\u062c\u0627\u0631 ({RENT_KIND[w['kind']]}) \u0644\u0639\u062f\u062f {w['unit_count']}", w["price"], set_("price"), expand=True),
                        kit.dropdown("\u0627\u0644\u0639\u0645\u0644\u0629", [(k, v["code"]) for k, v in app.cur.items()], w["cur"], set_("cur"), expand=True)], spacing=14),
                ft.Row([kit.field("\u0627\u0644\u0636\u0631\u064a\u0628\u0629 \u0639\u0644\u0649 \u0627\u0644\u0625\u064a\u062c\u0627\u0631 %", w["tax"], set_("tax"), expand=True),
                        kit.field("\u0627\u0644\u062a\u0623\u0645\u064a\u0646 (\u0623\u0645\u0627\u0646\u0629)", w["deposit"], set_("deposit"), expand=True)], spacing=14)
            ], spacing=14)),
            kit.section("\u0627\u0644\u062e\u062f\u0645\u0627\u062a \u0648\u0627\u0644\u0634\u0631\u0648\u0637", ft.Column([
                kit.field("\u062c\u0628\u0627\u064a\u0629 \u0627\u0644\u062e\u062f\u0645\u0627\u062a (\u0643\u0647\u0631\u0628\u0627\u0621 \u0648\u0645\u0627\u0621 \u0648\u0635\u064a\u0627\u0646\u0629) - \u0645\u0628\u0644\u063a \u062b\u0627\u0628\u062a", w["service"], set_("service")),
                ft.Row([kit.field("\u0641\u062a\u0631\u0629 \u0627\u0644\u0633\u0645\u0627\u062d (\u0623\u064a\u0627\u0645)", w["grace"], set_("grace"), width=240),
                        ft.Container(ft.Switch(label="\u062a\u0641\u0639\u064a\u0644 \u063a\u0631\u0627\u0645\u0629 \u0627\u0644\u062a\u0623\u062e\u064a\u0631", value=w["late"], on_change=lambda e: w.update(late=e.control.value)), alignment=ft.alignment.center_left, expand=True)], spacing=14)
            ], spacing=14))
        ], spacing=14)
    else:
        d = data()
        dec = int(app.cur[d["currency_id"]]["decimals"])
        d["end_date"] = C.end_date_for(d["start_date"], d["rent_kind"], d["qty"]).isoformat()
        insts = C.build_installments(d, dec)
        first = insts[0]
        rows = [[i["due_date"], money(app, D(i["rent"]) + D(i["tax"]) + D(i["service"]), d["currency_id"])] for i in insts]
        body = ft.Column([kit.kv("\u0639\u062f\u062f \u0627\u0644\u0648\u062d\u062f\u0627\u062a", str(d["unit_count"])),
                          kit.kv("\u0623\u0631\u0642\u0627\u0645 \u0627\u0644\u0634\u0642\u0642", ", ".join(map(str, parse_unit_numbers(d["unit_numbers"])))),
                          kit.kv("الوحدة", unit["code"]), kit.kv("المستأجر", repo.get("tenants", d["tenant_id"])["name"]),
                          kit.kv("من / إلى", f"{d['start_date']} → {d['end_date']}"),
                          kit.text("ملخص القسط الأول", 15, "bold"),
                          kit.kv("الإيجار", money(app, first["rent"], d["currency_id"])), kit.kv("ضريبة الإيجار", money(app, first["tax"], d["currency_id"])),
                          kit.kv("جباية الخدمات", money(app, first["service"], d["currency_id"])),
                          kit.kv("المجموع المستحق", money(app, D(first["rent"]) + D(first["tax"]) + D(first["service"]), d["currency_id"]), True),
                          kit.kv("التأمين (أمانة)", money(app, d["deposit"], d["currency_id"])),
                          kit.info_box("التأمين أمانة مستقلة ولا يدخل في الإيراد. السعر والضريبة يُنسخان إلى العقد، فلا يتأثر بتغيير الفئة لاحقاً.", "info"),
                          kit.text("جدول الاستحقاق", 15, "bold"), kit.table(["التاريخ", "المبلغ"], rows[:24])], spacing=8)
    back = kit.button("السابق", lambda e: (w.update(step=max(0, w["step"] - 1)), app.refresh()), "secondary")
    footer = ft.Row([back, ft.Row([kit.button("حفظ كمسودة", lambda e: save(False), "secondary") if w["step"] == 3 else ft.Container(),
                                   kit.button("اعتماد العقد" if w["step"] == 3 else f"التالي: {STEPS[w['step'] + 1]}", nxt)], spacing=8)],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
    return kit.page_body([kit.header("\u0639\u0642\u062f \u0625\u064a\u062c\u0627\u0631 \u062c\u062f\u064a\u062f", "\u0625\u0646\u0634\u0627\u0621 \u0639\u0642\u062f \u0648\u0645\u0631\u0627\u062c\u0639\u0629 \u062a\u0641\u0627\u0635\u064a\u0644\u0647 \u0642\u0628\u0644 \u0627\u0644\u0627\u0639\u062a\u0645\u0627\u062f", [kit.button("\u0627\u0644\u0639\u0648\u062f\u0629", lambda e: (app.state.pop("wiz", None), app.go("contracts")), "secondary")]),
                          stepper(), kit.card(ft.Column([body, ft.Divider(height=1, color=c("line")), footer], spacing=18), padding=22)])
