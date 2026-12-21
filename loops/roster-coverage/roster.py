"""Audit a roster snapshot. Reads JSON, writes JSON, never changes the schedule."""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def instant(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d(Z|[+-]\d\d:\d\d)", value
    ):
        raise ValueError("expected YYYY-MM-DDThh:mm with Z or an explicit offset")
    if value[-1] != "Z" and (value[-6:] == "-00:00" or int(value[-2:]) >= 60):
        raise ValueError("invalid or unknown UTC offset")
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid date, time or offset") from exc


def utc(time):
    return time.strftime("%Y-%m-%dT%H:%MZ")


def read_events(snapshot):
    """Convert half-open intervals to events. A shift ID identifies one row."""
    if not isinstance(snapshot, dict) or set(snapshot) != {"requirements", "shifts"}:
        raise ValueError("expected requirements and shifts")
    events = defaultdict(list)
    ids, desks = set(), set()
    for kind in ("requirements", "shifts"):
        rows = snapshot[kind]
        if not isinstance(rows, list) or (kind == "requirements" and not rows):
            raise ValueError(f"invalid {kind} list")
        required = kind == "requirements"
        names = {"desk", "start", "end"} | ({"min"} if required else {"id", "person"})
        for i, row in enumerate(rows, 1):
            where = f"{kind} row {i}"
            if not isinstance(row, dict) or set(row) != names:
                raise ValueError(f"{where}: expected {sorted(names)}")
            for field in names - {"min"}:
                val = row[field]
                if not isinstance(val, str) or not val or val != val.strip():
                    raise ValueError(f"{where}: invalid {field}")
            try:
                start, end = instant(row["start"]), instant(row["end"])
            except ValueError as exc:
                raise ValueError(f"{where}: {exc}") from exc
            if start >= end:
                raise ValueError(f"{where}: end must be later than start")
            if required:
                if type(row["min"]) is not int or row["min"] <= 0:
                    raise ValueError(f"{where}: minimum must be a positive integer")
                desks.add(row["desk"])
            else:
                if row["desk"] not in desks:
                    raise ValueError(f"{where}: unknown desk")
                if row["id"] in ids:
                    raise ValueError(f"{where}: duplicate shift id")
                ids.add(row["id"])
            events[start].append((True, row))
            events[end].append((False, row))
    return events


def audit(snapshot):
    events = read_events(snapshot)
    needed, active = {}, {}
    segments = []
    times = sorted(events)
    for start, end in zip(times, times[1:]):
        # Process departures before arrivals so adjoining shifts never overlap.
        for opening, row in sorted(events[start], key=lambda event: event[0]):
            requirement = "min" in row
            table = needed if requirement else active
            key = row["desk"] if requirement else row["id"]
            if opening:
                if key in table:
                    raise ValueError(f"overlapping requirements for {key}")
                table[key] = row
            else:
                del table[key]
        people = defaultdict(list)
        for shift in active.values():
            people[shift["person"]].append(shift)
        staff = defaultdict(set)
        conflicts = []
        for person, shifts in sorted(people.items()):
            desks = {s["desk"] for s in shifts}
            if len(desks) > 1:
                conflicts.append({"person": person, "shift_ids": sorted(s["id"] for s in shifts)})
            else:
                staff[shifts[0]["desk"]].add(person)
        gaps = []
        for desk, rule in sorted(needed.items()):
            assigned = sorted(staff[desk])
            if len(assigned) < rule["min"]:
                gaps.append({"desk": desk, "min": rule["min"], "present": assigned,
                             "short": rule["min"] - len(assigned)})
        if not (gaps or conflicts):
            continue
        details = {"gaps": gaps, "conflicts": conflicts}
        if segments and segments[-1]["end"] == utc(start) and segments[-1]["findings"] == details:
            segments[-1]["end"] = utc(end)
        else:
            segments.append({"start": utc(start), "end": utc(end), "findings": details})
    return {"decision": "review" if segments else "covered", "intervals": segments}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--expect", type=Path, help="compare the full result with reviewed JSON")
    args = parser.parse_args()
    try:
        result = audit(json.loads(args.snapshot.read_text(encoding="utf-8-sig")))
        print(json.dumps(result, indent=2, sort_keys=True))
        if args.expect:
            expected = json.loads(args.expect.read_text(encoding="utf-8-sig"))
            if json.dumps(expected, sort_keys=True) != json.dumps(result, sort_keys=True):
                parser.error("result differs from the reviewed report")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

