"""تنسيق المبالغ والعملات: ###,### أو ###,###.## حسب عدد أصفار العملة."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_ARABIC_INDIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
_TO_LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬،", "01234567890123456789.,,")


def D(value) -> Decimal:
    if value is None or value == "":
        return Decimal(0)
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def quantize(value, decimals: int) -> Decimal:
    q = Decimal(1).scaleb(-int(decimals))
    return D(value).quantize(q, rounding=ROUND_HALF_UP)


def fmt(value, decimals: int = 0, eastern_digits: bool = False) -> str:
    """1234567.5 → '1,234,568' (0 خانات) أو '1,234,567.50' (خانتان)."""
    v = quantize(value, decimals)
    s = f"{v:,.{int(decimals)}f}"
    return s.translate(_ARABIC_INDIC) if eastern_digits else s


def fmt_cur(value, currency: dict, eastern_digits: bool = False) -> str:
    return f"{fmt(value, currency.get('decimals', 0), eastern_digits)} {currency.get('symbol') or currency.get('code', '')}".strip()


def parse(text) -> Decimal:
    """يقبل الأرقام العربية والفواصل: '١٬٢٣٤٫٥' → Decimal('1234.5')."""
    if isinstance(text, (int, float, Decimal)):
        return D(text)
    s = str(text).strip().translate(_TO_LATIN).replace(",", "").replace(" ", "")
    if not s:
        return Decimal(0)
    try:
        return Decimal(s)
    except InvalidOperation as e:
        raise ValueError(f"مبلغ غير صالح: {text!r}") from e


def convert(amount, src: dict, dst: dict) -> Decimal:
    """rate = قيمة وحدة العملة بالعملة الرئيسية. التحويل ثم التقريب لخانات الهدف."""
    if src["code"] == dst["code"]:
        return D(amount)
    main_value = D(amount) * D(src["rate"])
    return quantize(main_value / D(dst["rate"]), dst.get("decimals", 0))


def amount_in_words_ar(n: int) -> str:
    """مبلغ بالحروف للعربية (للسندات). يدعم حتى المليارات."""
    if n == 0:
        return "صفر"
    ones = ["", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة",
            "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر", "ستة عشر", "سبعة عشر",
            "ثمانية عشر", "تسعة عشر"]
    tens = ["", "", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]
    hundreds = ["", "مائة", "مائتان", "ثلاثمائة", "أربعمائة", "خمسمائة", "ستمائة", "سبعمائة",
                "ثمانمائة", "تسعمائة"]

    def below_1000(x):
        parts = []
        h, r = divmod(x, 100)
        if h:
            parts.append(hundreds[h])
        if r:
            if r < 20:
                parts.append(ones[r])
            else:
                t, o = divmod(r, 10)
                parts.append((ones[o] + " و" if o else "") + tens[t] if o else tens[t])
        return " و".join(parts)

    scales = [(10**9, "مليار", "ملياران", "مليارات"), (10**6, "مليون", "مليونان", "ملايين"),
              (10**3, "ألف", "ألفان", "آلاف")]
    parts = []
    for base, one, two, many in scales:
        q, n = divmod(n, base)
        if q:
            if q == 1:
                parts.append(one)
            elif q == 2:
                parts.append(two)
            elif q <= 10:
                parts.append(f"{below_1000(q)} {many}")
            else:
                parts.append(f"{below_1000(q)} {one}")
    if n:
        parts.append(below_1000(n))
    return " و".join(parts)
