from collections import deque


def _intervals(rows, field):
    if type(rows) is not list:
        raise ValueError(f"{field} must be an array of intervals")
    result = []
    for index, row in enumerate(rows):
        if type(row) is not list or len(row) != 2:
            raise ValueError(f"{field}[{index}] must be [start, end]")
        a, b = row
        if type(a) is not int or type(b) is not int or a < 0 or b <= a:
            raise ValueError(
                f"{field}[{index}] requires integer minutes with 0 <= start < end"
            )
        result.append((a, b))
    return sorted(result)


def _partition(shifts, maintenance):
    blocks = deque()
    for a, b in maintenance:
        if blocks and a <= blocks[-1][1]:
            blocks[-1][1] = max(blocks[-1][1], b)
        else:
            blocks.append([a, b])
    downtime = []
    free = []
    for start, end in shifts:
        cursor = start
        while blocks and blocks[0][1] <= start:
            blocks.popleft()
        while blocks and blocks[0][0] < end:
            a, b = blocks[0]
            if cursor < a:
                free.append([cursor, a])
            cursor = min(end, b)
            downtime.append([max(start, a), cursor])
            if b > end:
                break
            blocks.popleft()
        if cursor < end:
            free.append([cursor, end])
    return downtime, free


def audit(data):
    fields = {
        "press_id",
        "order_id",
        "promised_units",
        "cycle_minutes",
        "setup_minutes",
        "shifts",
        "maintenance",
    }
    if type(data) is not dict:
        raise ValueError("Expected one press order object")
    missing = fields.difference(data)
    if missing:
        raise ValueError("Missing fields: " + ", ".join(sorted(missing)))
    extra = set(data).difference(fields)
    if extra:
        raise ValueError("Unexpected fields: " + ", ".join(sorted(map(str, extra))))
    for key in ("press_id", "order_id"):
        if type(data[key]) is not str or not data[key].strip():
            raise ValueError(f"{key} must be a nonempty string")
    for key, minimum in (
        ("promised_units", 1),
        ("cycle_minutes", 1),
        ("setup_minutes", 0),
    ):
        if type(data[key]) is not int or data[key] < minimum:
            raise ValueError(f"{key} must be an integer of at least {minimum}")
    shifts = _intervals(data["shifts"], "shifts")
    maintenance = _intervals(data["maintenance"], "maintenance")
    if not shifts:
        raise ValueError("At least one shift is required")
    if any(current[0] < previous[1] for previous, current in zip(shifts, shifts[1:])):
        raise ValueError("Shifts for one press must not overlap")
    promised = data["promised_units"]
    cycle = data["cycle_minutes"]
    setup = data["setup_minutes"]
    downtime, free = _partition(shifts, maintenance)
    shift_minutes = sum(b - a for a, b in shifts)
    lost = sum(b - a for a, b in downtime)
    available = shift_minutes - lost
    ready = setup == 0
    placement = None
    ledger = []
    for a, b in free:
        length = b - a
        charge = 0
        if not ready and length >= setup:
            placement = [a, a + setup]
            charge = setup
            ready = True
        units = (length - charge) // cycle if ready else 0
        ledger.append(
            {
                "window": [a, b],
                "setup_minutes": charge,
                "units": units,
                "idle_minutes": length - charge - units * cycle,
            }
        )
    capacity = sum(row["units"] for row in ledger)
    used = sum(row["setup_minutes"] for row in ledger)
    idle = sum(row["idle_minutes"] for row in ledger)
    production = capacity * cycle
    if used != (setup if ready else 0) or available != used + production + idle:
        raise RuntimeError("Capacity ledger failed minute reconciliation")
    shortfall = max(0, promised - capacity)
    if not ready:
        status = "setup_blocked"
        action = f"Find a continuous setup window of at least {setup} minutes and reassess production capacity."
    elif shortfall:
        status = "shortfall"
        noun = "unit" if shortfall == 1 else "units"
        action = f"Limit the promise to {capacity} units or verify additional uninterrupted capacity for {shortfall} more {noun}."
    else:
        status = "feasible"
        action = (
            "Retain the audited windows and setup conditions to support the promise."
        )
    return {
        "press_id": data["press_id"],
        "order_id": data["order_id"],
        "status": status,
        "promised_units": promised,
        "attainable_units": capacity,
        "shortfall_units": shortfall,
        "cycle_minutes": cycle,
        "required_production_minutes": promised * cycle,
        "minimum_required_minutes": promised * cycle + setup,
        "shift_minutes": shift_minutes,
        "downtime_minutes": lost,
        "available_minutes": available,
        "setup_minutes_required": setup,
        "setup_minutes_used": used,
        "setup_window": placement,
        "production_minutes": production,
        "idle_minutes": idle,
        "downtime": downtime,
        "windows": ledger,
        "action": action,
    }
