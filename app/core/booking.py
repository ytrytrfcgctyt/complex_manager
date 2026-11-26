"""الحجز بالتقويم (يومي/ليلة/ساعي): يمنع تداخل حجزين للوحدة نفسها."""
from __future__ import annotations

from datetime import datetime

from ..data.base import Repository
from ..data.errors import ValidationError
from ..data.ops import Batch
from . import security
from .inventory import InventoryService

FMT = "%Y-%m-%d %H:%M"


def _dt(s) -> datetime:
    s = str(s).replace("T", " ")
    for f in ("%Y-%m-%d %H:%M:%S", FMT, "%Y-%m-%d"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    raise ValidationError(f"تاريخ/وقت غير صالح: {s}")


def overlaps(a_start, a_end, b_start, b_end) -> bool:
    """نصف مفتوح: حجز ينتهي 14:00 لا يتعارض مع حجز يبدأ 14:00."""
    return _dt(a_start) < _dt(b_end) and _dt(a_end) > _dt(b_start)


class BookingService:
    def __init__(self, repo: Repository):
        self.repo = repo

    def conflicts(self, unit_id: int, start, end, ignore_id: int | None = None) -> list[dict]:
        out = []
        for bk in self.repo.select("bookings", {"unit_id": unit_id}):
            if bk["status"] == "cancelled" or (ignore_id and bk["id"] == ignore_id):
                continue
            if overlaps(start, end, bk["start_dt"], bk["end_dt"]):
                out.append(bk)
        return out

    def create(self, unit_id: int, tenant_id: int, start, end, deposit=0, status="tentative",
               note="", role="admin", unit_count=1) -> int:
        security.require(role, "bookings", "c")
        if _dt(end) <= _dt(start):
            raise ValidationError("نهاية الحجز يجب أن تكون بعد بدايته")
        unit = self.repo.get("units", unit_id)
        if not unit:
            raise ValidationError("الوحدة غير موجودة")
        if unit["rent_kind"] == "month":
            raise ValidationError("هذه الوحدة تُؤجَّر شهرياً ولا تقبل حجزاً قصيراً")
        InventoryService(self.repo).require_available(unit_id, unit_count)
        return self.repo.insert("bookings", {
            "unit_id": unit_id, "tenant_id": tenant_id, "start_dt": str(start), "end_dt": str(end),
            "unit_count": int(unit_count), "status": status, "deposit": deposit, "note": note})

    def confirm(self, booking_id: int, role="admin"):
        security.require(role, "bookings", "u")
        bk = self.repo.get("bookings", booking_id)
        self.repo.update("bookings", booking_id, {"status": "confirmed"}, bk["version"])

    def cancel(self, booking_id: int, reason: str, role="admin"):
        security.require(role, "bookings", "u")
        if not reason.strip():
            raise ValidationError("سبب الإلغاء إلزامي")
        bk = self.repo.get("bookings", booking_id)
        self.repo.update("bookings", booking_id, {"status": "cancelled", "note": reason}, bk["version"])

    def week(self, unit_id: int, start_day: str, days: int = 7) -> list[dict]:
        """حجوزات أسبوع لعرضها في التقويم."""
        s = _dt(start_day)
        e = s.replace(hour=23, minute=59) + (_dt(start_day) - _dt(start_day))
        from datetime import timedelta
        e = s + timedelta(days=days)
        return [b for b in self.repo.select("bookings", {"unit_id": unit_id}, order="start_dt")
                if b["status"] != "cancelled" and overlaps(s, e, b["start_dt"], b["end_dt"])]
