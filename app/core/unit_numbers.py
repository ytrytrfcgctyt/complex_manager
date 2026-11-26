"""Serial-number helpers for interchangeable inventory pools."""
from __future__ import annotations

import json
from datetime import date


def parse_unit_numbers(value) -> list[int]:
    if isinstance(value, (list, tuple)):
        raw = value
    else:
        try:
            raw = json.loads(value or "[]")
        except (TypeError, ValueError):
            raw = []
    result = []
    for item in raw if isinstance(raw, (list, tuple)) else []:
        try:
            number = int(item)
        except (TypeError, ValueError):
            continue
        if number > 0 and number not in result:
            result.append(number)
    return result


def available_unit_numbers(repo, unit_id: int, total: int, counts: dict | None = None,
                           today: date | None = None) -> list[int]:
    """Return free serials; legacy anonymous allocations occupy the lowest free numbers."""
    today = today or date.today()
    total = max(0, int(total))
    counts = counts or {"rented": 0, "reserved": 0, "maintenance": 0}
    occupied = set()
    contracts = repo.select("contracts", {"unit_id": unit_id})
    for contract in contracts:
        if contract.get("status") not in ("active", "draft"):
            continue
        if contract.get("status") == "draft" and str(contract.get("end_date") or "9999-12-31")[:10] < today.isoformat():
            continue
        occupied.update(n for n in parse_unit_numbers(contract.get("unit_numbers")) if n <= total)

    allocated = sum(int(counts.get(key, 0) or 0) for key in ("rented", "reserved", "maintenance"))
    anonymous = max(0, allocated - len(occupied))
    for number in range(1, total + 1):
        if anonymous <= 0:
            break
        if number not in occupied:
            occupied.add(number)
            anonymous -= 1
    return [number for number in range(1, total + 1) if number not in occupied]
