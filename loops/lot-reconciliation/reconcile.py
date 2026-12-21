"""Offline reference for the three lot actions. No external services."""
import json
import sys
from pathlib import Path


def index(rows, width):
    if not isinstance(rows, list):
        raise ValueError("expected an array")
    result = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != width:
            raise ValueError("invalid row shape")
        key = tuple(row[:min(width, 3)])
        if any(type(x) is not str or not x or x.strip() != x for x in key):
            raise ValueError("invalid identifier")
        if key in result:
            raise ValueError("duplicate key")
        units = row[-1] if width == 4 else 0
        if type(units) is not int or units < 0:
            raise ValueError("invalid quantity")
        result[key] = units
    return result


def validate(data):
    if not isinstance(data, dict) or set(data) != {"scope", "stock", "holds"}:
        raise ValueError("expected scope, stock and holds")
    scope = set(index(data["scope"], 2))
    if not scope:
        raise ValueError("empty scope")
    return scope, index(data["stock"], 4), index(data["holds"], 4)


def compare(scope, stock, holds):
    report = []
    for key in sorted(stock.keys() | holds.keys()):
        if key[1:] not in scope:
            continue
        qty, held = stock.get(key), holds.get(key)
        if qty is None:
            status = "missing_stock"
        elif held is None:
            status = "missing_hold"
        elif qty == held:
            status = "balanced"
        else:
            status = "short" if held < qty else "excess"
        report.append([*key, qty, held, status])
    return report


def verify(scope, stock, holds, report):
    expected = {k for k in (*stock, *holds) if k[1:] in scope}
    if len(report) != len(expected) or {tuple(r[:3]) for r in report} != expected:
        raise ValueError("coverage mismatch")
    missing = sorted(scope - {key[1:] for key in stock})
    return {"checked": len(report), "absent_from_stock": [list(k) for k in missing],
            "exceptions": sum(r[-1] != "balanced" for r in report)}


def run(data):
    inputs = validate(data)
    rows = compare(*inputs)
    return {"report": rows, "coverage": verify(*inputs, rows)}


if __name__ == "__main__":
    print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))), indent=2))
