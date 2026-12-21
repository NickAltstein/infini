from datetime import date, timedelta


def _date(value):
    if not isinstance(value, str):
        raise ValueError("Expected a YYYY-MM-DD date")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Expected a YYYY-MM-DD date")
    return parsed


def _integer(value, minimum):
    if type(value) is not int or value < minimum:
        raise ValueError(f"Expected an integer >= {minimum}")
    return value


def _rows(data, collection, identifier):
    rows = data.get(collection)
    if not isinstance(rows, list):
        raise ValueError(f"{collection} must be a list")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected a record")
        for field in (identifier, "warehouse", "sku"):
            value = row.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid {field}")
        if row[identifier] in seen:
            raise ValueError(f"Duplicate {identifier}")
        seen.add(row[identifier])
        _integer(row.get("units"), 1)
        yield row


def audit(data):
    """Validate a stock snapshot and return a stable FEFO rehearsal without mutating it.

    Expiry floors are inclusive. Exclusions reflect balances at each decision.
    Invalid snapshots raise ValueError.
    """
    if not isinstance(data, dict):
        raise ValueError("Expected a snapshot")
    as_of = _date(data.get("as_of"))
    groups, balances, queue = {}, [], []
    for row in _rows(data, "lots", "lot"):
        expiry = _date(row.get("expires"))
        balance = {k: row[k] for k in ("lot", "warehouse", "sku", "expires")}
        balance.update(opening=row["units"], allocated=0, remaining=row["units"])
        balances.append(balance)
        key = (row["warehouse"], row["sku"])
        groups.setdefault(key, []).append((expiry, balance))
    for group in groups.values():
        group.sort(key=lambda item: item[0])

    for row in _rows(data, "requests", "request"):
        use = _date(row.get("use_on"))
        if use < as_of:
            raise ValueError("Use date precedes snapshot")
        days = _integer(row.get("min_days"), 0)
        try:
            floor = use + timedelta(days=days)
        except OverflowError as exc:
            raise ValueError("Expiry floor out of range") from exc
        queue.append((use, floor, row))
    queue.sort(key=lambda item: item[0])

    plan, shortages = [], []
    totals = dict(
        on_hand=sum(b["opening"] for b in balances),
        requested=0,
        allocated=0,
        remaining=0,
        short=0,
        full=0,
        partial=0,
        unfilled=0,
    )
    for use, floor, row in queue:
        key = (row["warehouse"], row["sku"])
        need = row["units"]
        draws, expired, below = [], [], []
        for expiry, balance in groups.get(key, ()):
            if not need:
                break
            available = balance["remaining"]
            if not available:
                continue
            lot = balance["lot"]
            if expiry < floor:
                excluded = expired if expiry < use else below
                excluded.append(dict(lot=lot, units=available))
                continue
            take = min(need, available)
            draws.append(dict(lot=lot, units=take))
            balance["remaining"] -= take
            balance["allocated"] += take
            need -= take

        allocated = row["units"] - need
        status = "full" if not need else "partial" if allocated else "unfilled"
        common = {k: row[k] for k in ("request", "warehouse", "sku", "use_on")}
        common.update(min_expiry=floor.isoformat())
        plan.append(
            dict(
                common,
                requested=row["units"],
                allocated=allocated,
                short=need,
                status=status,
                draws=draws,
            )
        )
        if need:
            shortages.append(
                dict(common, short=need, expired=expired, below_minimum=below)
            )
        totals["requested"] += row["units"]
        totals["allocated"] += allocated
        totals["short"] += need
        totals[status] += 1
    totals["remaining"] = sum(b["remaining"] for b in balances)
    return dict(
        as_of=as_of.isoformat(),
        totals=totals,
        plan=plan,
        shortages=shortages,
        balances=balances,
    )
