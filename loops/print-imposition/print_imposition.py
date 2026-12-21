from collections import defaultdict


def _integer(value, upper):
    return type(value) is int and 1 <= value <= upper


def _validate(data):
    if type(data) is not dict or set(data) != {"pdf_pages", "layout", "sheets"}:
        raise ValueError("Invalid job fields")
    n, sheets = data["pdf_pages"], data["sheets"]
    if not _integer(n, 400) or data["layout"] != "saddle-stitch-ltr-tail-null-v1":
        raise ValueError("Invalid page count or layout")
    if type(sheets) is not list or not 1 <= len(sheets) <= 100:
        raise ValueError("Expected 1 through 100 sheets")
    plan = {}
    for record in sheets:
        if type(record) is not dict or set(record) != {"sheet", "front", "back"}:
            raise ValueError("Invalid sheet fields")
        sid = record["sheet"]
        if not _integer(sid, 100) or sid in plan:
            raise ValueError("Invalid or duplicate sheet ID")
        for face in ("front", "back"):
            values = record[face]
            if type(values) is not list or len(values) != 2:
                raise ValueError("Each face requires two positions")
            if any(v is not None and not _integer(v, n) for v in values):
                raise ValueError("Invalid PDF page number")
        plan[sid] = record["front"] + record["back"]
    return n, plan


def _positions(plan):
    names = ("front.left", "front.right", "back.left", "back.right")
    return {
        f"S{sid}.{name}": value
        for sid in sorted(plan)
        for name, value in zip(names, plan[sid])
    }


def audit(data):
    """Audit a saddle-stitch plan without modifying it; raise ValueError for malformed jobs."""
    n, plan = _validate(data)
    padded = (n + 3) // 4 * 4
    reference = {}
    for k in range(padded // 4):
        low, high = 1 + 2 * k, padded - 2 * k
        reference[k + 1] = [
            v if v <= n else None for v in (high, low, low + 1, high - 1)
        ]
    expected = _positions(reference)
    actual = _positions(plan)
    missing_sheets = sorted(reference.keys() - plan.keys())
    extra_sheets = sorted(plan.keys() - reference.keys())

    occurrences = defaultdict(list)
    for slot, page in actual.items():
        if page is not None:
            occurrences[page].append(slot)
    missing_pages = [p for p in range(1, n + 1) if p not in occurrences]
    repeated = [
        {"page": p, "slots": occurrences[p]}
        for p in sorted(occurrences)
        if len(occurrences[p]) > 1
    ]

    errors, displaced = [], {}
    for slot, wanted in expected.items():
        if slot not in actual or actual[slot] == wanted:
            continue
        found = actual[slot]
        errors.append({"slot": slot, "expected": wanted, "actual": found})
        if wanted is not None and found is not None:
            displaced[wanted] = found
    swaps = sorted(
        [a, b]
        for a, b in displaced.items()
        if a < b
        and displaced.get(b) == a
        and len(occurrences[a]) == len(occurrences[b]) == 1
    )
    blanks = {
        "expected": [s for s, v in expected.items() if v is None],
        "actual": [s for s, v in actual.items() if v is None],
    }
    hold = any((missing_sheets, extra_sheets, errors, missing_pages, repeated))
    return {
        "decision": "HOLD" if hold else "PASS",
        "pdf_pages": n,
        "padded_pages": padded,
        "expected_sheets": len(reference),
        "planned_sheets": len(plan),
        "missing_sheets": missing_sheets,
        "extra_sheets": extra_sheets,
        "missing_pages": missing_pages,
        "repeated_pages": repeated,
        "blank_slots": blanks,
        "swapped_page_pairs": swaps,
        "slot_errors": errors,
    }
