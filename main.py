import flet as ft

from app.ui.app import App


def main(page: ft.Page):
    a = App(page)
    if a.cfg.get("configured") and a.cfg["mode"] == "local":
        try:
            a.auto_enter_local()  # المحلي: مستخدم واحد، دخول مباشر
        except Exception as e:
            a.log_error(e)


if __name__ == "__main__":
    ft.app(target=main)


# http://127.0.0.1/complex_api/api.php
