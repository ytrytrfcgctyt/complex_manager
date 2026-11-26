"""الترجمة: قاموس لكل لغة (ar/ckb/en) ودالة t("key") بتبديل فوري دون إعادة تشغيل.

ckb = الكردية السورانية (إقليم كردستان العراق)، تُكتب بالحرف العربي المعدّل وRTL.
"""
from __future__ import annotations

import json
import os
import re
import threading

_DIR = os.path.dirname(os.path.abspath(__file__))
LANGS = {"ar": {"name": "العربية", "rtl": True}, "ckb": {"name": "کوردی", "rtl": True},
         "en": {"name": "English", "rtl": False}}
DEFAULT = "ar"
_data: dict[str, dict[str, str]] = {}
_lang = DEFAULT
_listeners: list = []
_lock = threading.Lock()


def _load(lang: str) -> dict:
    if lang not in _data:
        with open(os.path.join(_DIR, f"{lang}.json"), encoding="utf-8") as f:
            _data[lang] = json.load(f)
    return _data[lang]


def set_language(lang: str):
    global _lang
    if lang not in LANGS:
        raise ValueError(f"لغة غير مدعومة: {lang}")
    _load(lang)
    with _lock:
        _lang = lang
        cbs = list(_listeners)
    for cb in cbs:                      # الواجهة تعيد رسم نفسها فوراً
        cb(lang)


def on_change(cb):
    _listeners.append(cb)


def language() -> str:
    return _lang


def is_rtl(lang: str | None = None) -> bool:
    return LANGS[lang or _lang]["rtl"]


def t(key: str, **kw) -> str:
    """يبحث في اللغة الحالية ثم الإنجليزية ثم العربية، وإلا يعيد المفتاح نفسه."""
    for lang in (_lang, "en", DEFAULT):
        s = _load(lang).get(key)
        if s is not None:
            return s.format(**kw) if kw else s
    return key


def missing_keys() -> dict[str, list[str]]:
    """مفاتيح ناقصة في كل لغة مقارنة بالعربية (للاختبار قبل الإصدار)."""
    base = set(_load("ar"))
    return {l: sorted(base - set(_load(l))) for l in LANGS if l != "ar"}


# ---------------------------------------------------------------- البحث (تطبيع الحروف)
_NORM = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ۆ": "و",
                       "ێ": "ی", "ڕ": "ر", "ڵ": "ل", "ە": "ه", "ڤ": "ف", "ھ": "ه", "ؤ": "و", "ئ": "ی"})
_DIACRITICS = re.compile(r"[ً-ٰٟـ]")
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_search(text: str) -> str:
    """ي/ی وك/ک وأ/ا وحروف السوراني تتساوى، فلا يفوت المستخدم نتائج عند البحث."""
    s = _DIACRITICS.sub("", (text or "").strip().lower()).translate(_DIGITS)
    return s.translate(_NORM)


def matches(query: str, *fields) -> bool:
    q = normalize_search(query)
    return all(tok in " ".join(normalize_search(str(f or "")) for f in fields) for tok in q.split())


# ---------------------------------------------------------------- الترتيب (أبجدية السوراني)
_CKB_ORDER = "ئابپتجچحخدرڕزژسشعغفڤقکگلڵمنوۆهەیێ"


def sort_key(text: str, lang: str | None = None):
    lang = lang or _lang
    if lang == "ckb":
        return [(_CKB_ORDER.find(ch) if ch in _CKB_ORDER else 100 + ord(ch)) for ch in text]
    return normalize_search(text)
