"""محاكاة خفيفة لـ flet لتشغيل منطق بناء الشاشات في الاختبارات (لا تتحقق من واجهة Flet الحقيقية)."""
import sys, types


class _Any:
    def __init__(self, *a, **k):
        self.__dict__.update(k); self._a = a
        if a and not hasattr(self, "value") and isinstance(a[0], str):
            self.value = a[0]
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return _Any()
    def __call__(self, *a, **k):
        return _Any()
    def update(self): pass


class _Mod(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        v = type(n, (_Any,), {})
        v.__getattr__ = lambda self, k: (_ for _ in ()).throw(AttributeError(k)) if k.startswith("__") else _Any()
        setattr(self, n, v); return v


def install():
    ft = _Mod("flet")
    class _NS(_Any):
        def __getattr__(self, n):
            if n.startswith("__"): raise AttributeError(n)
            return _Any()
    for n in ("alignment", "border", "padding", "Icons", "Colors", "FontWeight", "ScrollMode", "MainAxisAlignment", "CrossAxisAlignment",
              "ThemeMode", "KeyboardType", "PagePlatform", "dropdown", "NavigationRailLabelType"):
        setattr(ft, n, _NS())
    class Control(_Any): pass
    ft.Control = Control
    for n in ("Container", "Column", "Row", "Text", "TextField", "Dropdown", "FilledButton", "OutlinedButton", "TextButton", "Divider", "ProgressBar", "Switch",
              "Icon", "AlertDialog", "SnackBar", "NavigationBar", "NavigationBarDestination", "Theme", "ButtonStyle", "RoundedRectangleBorder", "FilePicker"):
        setattr(ft, n, type(n, (Control,), {}))
    ft.Page = _Any
    sys.modules["flet"] = ft
    return ft
