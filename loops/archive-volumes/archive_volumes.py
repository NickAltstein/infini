import re
from collections import defaultdict
from itertools import pairwise


def _fields(obj, keys):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError("Invalid or unexpected fields")


def _code(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("Invalid code")


def _validate(data):
    _fields(data, ("from_dept", "to_dept", "manifest", "boxes"))
    for key in ("from_dept", "to_dept"):
        _code(data[key], r"D-[0-9]{2}")
    if data["from_dept"] == data["to_dept"]:
        raise ValueError("Departments must differ")
    for key in ("manifest", "boxes"):
        rows = data[key]
        if not isinstance(rows, list) or (key == "manifest" and not rows):
            raise ValueError("Invalid record array")
        seen = set()
        fields = {"series", "first", "last"}
        if key == "boxes":
            fields.add("box")
        for row in rows:
            _fields(row, fields)
            _code(row["series"], r"S-[0-9]{3}")
            if key == "boxes":
                _code(row["box"], r"B-[0-9]{3}")
            identity = row["box"] if key == "boxes" else row["series"]
            if identity in seen:
                raise ValueError("Duplicate identifier")
            seen.add(identity)
            a, b = row["first"], row["last"]
            if type(a) is not int or type(b) is not int or not 1 <= a <= b:
                raise ValueError("Invalid inclusive span")


def _reconcile(series, span, labels):
    events = defaultdict(list)
    required = claimed = 0
    if span is not None:
        lo, hi = span
        required = hi - lo + 1
        events[lo] = []
        events[hi + 1] = []
    for row in labels:
        a, b, box = row["first"], row["last"], row["box"]
        events[a].append((box, True))
        events[b + 1].append((box, False))
        claimed += b - a + 1
    active = set()
    findings = []
    missing = extra = outside = 0
    for start, end in pairwise(sorted(events)):
        for box, entering in events[start]:
            if entering:
                active.add(box)
            else:
                active.remove(box)
        width, count = end - start, len(active)
        flags = []
        if count > 1:
            flags.append("overlap")
        if span is not None and lo <= start <= hi:
            if not count:
                flags.append("gap")
                missing += width
            else:
                extra += width * (count - 1)
        elif count:
            flags.append("unlisted_series" if span is None else "outside_manifest")
            outside += width * count
        if flags:
            findings.append(
                {
                    "first": start,
                    "last": end - 1,
                    "flags": flags,
                    "boxes": sorted(active),
                }
            )
    if required - missing + extra + outside != claimed:
        raise ValueError("Inconsistent claim accounting")
    return {
        "series": series,
        "manifest": span,
        "required": required,
        "claimed": claimed,
        "missing": missing,
        "extra_in_range": extra,
        "outside_claims": outside,
        "findings": findings,
    }


def audit(data):
    """Validate a handover and reconcile inclusive label spans by boundary sweep.

    Return ordered coverage reports and a review decision without mutating input.
    Raise ValueError for malformed batches or inconsistent claim accounting.
    """
    _validate(data)
    manifest = {r["series"]: [r["first"], r["last"]] for r in data["manifest"]}
    groups = defaultdict(list)
    for row in data["boxes"]:
        groups[row["series"]].append(row)
    reports = [
        _reconcile(s, manifest.get(s), groups.get(s, ()))
        for s in sorted(manifest.keys() | groups.keys())
    ]
    counts = ("required", "claimed", "missing", "extra_in_range", "outside_claims")
    totals = {k: sum(r[k] for r in reports) for k in counts}
    hold = any(r["findings"] for r in reports)
    return {
        "from_dept": data["from_dept"],
        "to_dept": data["to_dept"],
        "decision": "HOLD" if hold else "READY_FOR_REVIEW",
        "box_count": len(data["boxes"]),
        "totals": totals,
        "series": reports,
    }
