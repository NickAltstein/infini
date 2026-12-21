"""Offline checks for this loop. No model or service calls."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from stock_expiry import audit

ROOT = Path(__file__).parent
data = json.loads((ROOT / "fixtures/input.json").read_text(encoding="utf-8"))


def test_checked_in_report():
    expected = (ROOT / "expected/report.json").read_text(encoding="utf-8")
    assert audit(data) == json.loads(expected)


def test_fixture():
    original = deepcopy(data)
    result = audit(data)
    assert data == original
    assert result == audit(data)
    assert result["totals"] == dict(
        on_hand=35,
        requested=24,
        allocated=20,
        remaining=15,
        short=4,
        full=4,
        partial=1,
        unfilled=2,
    )
    assert [p["request"] for p in result["plan"]] == [
        "R9",
        "R2",
        "R3",
        "R4",
        "R5",
        "R8",
        "R6",
    ]
    assert result["plan"][0]["draws"] == [
        dict(lot="Z9", units=5),
        dict(lot="A1", units=2),
    ]
    assert result["plan"][1]["draws"] == [
        dict(lot="A1", units=2),
        dict(lot="L2", units=2),
    ]
    a, b, c = result["shortages"]
    assert a["below_minimum"] == [dict(lot="D5", units=4), dict(lot="M7", units=3)]
    assert b["expired"] == [dict(lot="Q0", units=2), dict(lot="M7", units=1)]
    assert c["below_minimum"] == [dict(lot="V1", units=6)]
    assert [b["remaining"] for b in result["balances"]] == [0, 0, 0, 1, 0, 2, 6, 6]
    assert all(
        b["opening"] == b["allocated"] + b["remaining"] for b in result["balances"]
    )


def test_inclusive_leap_day_and_isolation():
    lot = dict(lot="X", warehouse="W", sku="A", expires="2028-02-29", units=3)
    req = dict(
        request="P", warehouse="W", sku="A", use_on="2028-02-28", min_days=1, units=2
    )
    snapshot = dict(
        as_of="2028-02-28",
        lots=[lot],
        requests=[req, dict(req, request="Q", warehouse="Y")],
    )
    report = audit(snapshot)
    assert report["plan"][0]["min_expiry"] == "2028-02-29"
    assert report["plan"][0]["draws"] == [dict(lot="X", units=2)]
    assert report["balances"][0]["remaining"] == 1
    assert report["shortages"] == [
        dict(
            request="Q",
            warehouse="Y",
            sku="A",
            use_on="2028-02-28",
            min_expiry="2028-02-29",
            short=2,
            expired=[],
            below_minimum=[],
        )
    ]


def test_empty_inventory():
    report = audit(dict(data, lots=[]))
    assert report["totals"]["unfilled"] == len(data["requests"])
    assert report["totals"]["short"] == report["totals"]["requested"]
    assert report["balances"] == []


@pytest.mark.parametrize(
    "group,field,value",
    [
        ("lots", "units", True),
        ("lots", "units", 0),
        ("lots", "expires", "2026-02-29"),
        ("lots", "sku", " "),
        ("lots", "warehouse", None),
        ("requests", "min_days", -1),
        ("requests", "min_days", False),
        ("requests", "units", 1.5),
        ("requests", "use_on", "2026-05-31"),
        ("requests", "min_days", 10**12),
    ],
)
def test_invalid_fields(group, field, value):
    snapshot = deepcopy(data)
    snapshot[group][0][field] = value
    with pytest.raises(ValueError):
        audit(snapshot)


def test_malformed_and_duplicates():
    for bad in [
        None,
        {},
        dict(data, as_of="20260601"),
        dict(data, lots=None),
        dict(data, requests=[None]),
    ]:
        with pytest.raises(ValueError):
            audit(bad)
    for group in ("lots", "requests"):
        with pytest.raises(ValueError):
            audit({**data, group: data[group] + [data[group][0]]})


def test_loop_artifacts_match_trace_shape():
    import yaml

    loop = yaml.safe_load((ROOT / "Loopfile.yaml").read_text(encoding="utf-8"))
    trace = json.loads((ROOT / "expected/trace.json").read_text(encoding="utf-8"))
    assert trace["loopfile"] == loop["name"]
    expected = [(s["id"], s["produces"]) for s in loop["STEPS"]]
    steps = [(s["id"], s["artifacts"]) for s in trace["steps"] if s["status"] == "ok"]
    assert trace["iterations"] >= 1
    assert steps == expected * trace["iterations"]
