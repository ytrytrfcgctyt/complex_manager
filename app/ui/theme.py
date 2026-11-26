"""مكان واحد للمظهر: ألوان فاتح/داكن/تلقائي ولون العلامة التجارية."""
import flet as ft


def build(brand: str, dark: bool) -> ft.Theme:
    return ft.Theme(color_scheme_seed=brand, font_family="Cairo", use_material3=True)


def apply(page: ft.Page, cfg: dict):
    page.theme = build(cfg.get("brand", "#1F6F5C"), False)
    page.dark_theme = build(cfg.get("brand", "#1F6F5C"), True)
    page.theme_mode = {"light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK}.get(cfg.get("theme"), ft.ThemeMode.SYSTEM)
