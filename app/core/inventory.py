"""Availability counts for grouped, interchangeable units."""
from __future__ import annotations

from datetime import date

from ..data.errors import ValidationError
from ..data.base import Repository


class InventoryService:
    def __init__(self, repo: Repository):
        self.repo = repo

    def snapshot(self, units=None, today: date | None = None) -> dict[int, dict[str, int]]:
        """Return current stock, rented, reserved, maintenance and vacant counts.

        All non-cancelled bookings whose end date has not passed reserve stock,
        regardless of their start date. Contract drafts and active contracts
        also reserve stock; started active contracts remain rented until they are
        explicitly evacuated, even if the contractual end date has passed.
        """
        today = today or date.today()
        units = list(units if units is not None else self.repo.select("units"))
        rows = {u["id"]: {"total": int(u.get("quantity") or 1), "rented": 0,
                          "reserved": 0, "maintenance": 0, "vacant": 0}
                for u in units}
        contract_history = set()
        booking_history = set()
        maintenance_history = set()
        for contract in self.repo.select("contracts"):
            unit_id = contract["unit_id"]
            if unit_id not in rows:
                continue
            contract_history.add(unit_id)
            if contract["status"] not in ("active", "draft"):
                continue
            end_date = str(contract.get("end_date") or "9999-12-31")[:10]
            # Drafts that expired no longer hold stock. An active contract keeps
            # occupying the unit until evacuation changes its status.
            if contract["status"] == "draft" and end_date < today.isoformat():
                continue
            count = int(contract.get("unit_count") or 1)
            start_date = str(contract.get("start_date") or "")[:10]
            state = "rented" if contract["status"] == "active" and start_date <= today.isoformat() else "reserved"
            rows[unit_id][state] += count

        for booking in self.repo.select("bookings"):
            unit_id = booking["unit_id"]
            if unit_id in rows:
                booking_history.add(unit_id)
                if booking["status"] != "cancelled" and str(booking.get("end_dt") or "")[:10] >= today.isoformat():
                    rows[unit_id]["reserved"] += int(booking.get("unit_count") or 1)

        for task in self.repo.select("maintenance"):
            unit_id = task["unit_id"]
            if unit_id in rows:
                maintenance_history.add(unit_id)
                if task["status"] in ("open", "in_progress"):
                    rows[unit_id]["maintenance"] += int(task.get("unit_count") or 0)

        # Preserve legacy manual statuses when a unit has no allocation records.
        for unit in units:
            counts = rows[unit["id"]]
            if (unit["id"] not in contract_history and unit["id"] not in booking_history and
                    unit["id"] not in maintenance_history and
                    not any(counts[k] for k in ("reserved", "maintenance", "rented"))):
                legacy = unit.get("status")
                if legacy in ("rented", "reserved", "maintenance"):
                    counts[legacy] = counts["total"]
            allocated = sum(counts[k] for k in ("rented", "reserved", "maintenance"))
            counts["vacant"] = max(0, counts["total"] - allocated)
            counts["overallocated"] = max(0, allocated - counts["total"])
        return rows

    def available(self, unit_id: int, today: date | None = None, snapshot=None) -> int:
        unit = self.repo.get("units", unit_id)
        if not unit:
            return 0
        counts = (snapshot or self.snapshot([unit], today))[unit_id]
        return counts["vacant"]

    def require_available(self, unit_id: int, count: int, today: date | None = None):
        count = int(count)
        if count < 1:
            raise ValidationError("عدد الوحدات يجب أن يكون 1 أو أكثر")
        available = self.available(unit_id, today)
        if count > available:
            raise ValidationError(f"العدد المطلوب {count}، والمتاح حالياً {available} فقط", code="capacity")

    def occupancy(self, today: date | None = None) -> dict:
        units = self.repo.select("units")
        counts = self.snapshot(units, today)
        total = sum(x["total"] for x in counts.values())
        rented = sum(x["rented"] for x in counts.values())
        return {"total": total, "rented": rented,
                "vacant": sum(x["vacant"] for x in counts.values()),
                "maintenance": sum(x["maintenance"] for x in counts.values()),
                "reserved": sum(x["reserved"] for x in counts.values()),
                "pct": (rented * 100 / total) if total else 0}
