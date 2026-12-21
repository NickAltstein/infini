"""Offline checks for this loop. No model or service calls."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from archive_volumes import audit

ROOT = Path(__file__).parent
data = json.loads((ROOT / "fixtures/input.json").read_text(encoding="utf-8"))


def test_checked_in_report():
    expected = (ROOT / "expected/report.json").read_text(encoding="utf-8")
    assert audit(data) == json.loads(expected)


def test_fixture():
    original = deepcopy(data)
    result = audit(data)
    assert data == original
    assert result["decision"] == "HOLD" and result["box_count"] == 7
    assert result["totals"] == dict(
        required=39, claimed=39, missing=7, extra_in_range=2, outside_claims=5
    )
    rows = result["series"]
    assert [r["series"] for r in rows] == ["S-100", "S-200", "S-300", "S-400", "S-900"]
    assert rows[0]["findings"] == [
        dict(first=107, last=108, flags=["overlap"], boxes=["B-011", "B-012"]),
        dict(first=112, last=113, flags=["gap"], boxes=[]),
    ]
    assert not rows[1]["findings"] and rows[2]["missing"] == 5
    assert [(f["first"], f["last"]) for f in rows[3]["findings"]] == [(6, 7), (13, 13)]
    assert rows[4]["manifest"] is None and rows[4]["findings"][0]["flags"] == [
        "unlisted_series"
    ]


def test_clean_adjacent_and_large():
    span = dict(series="S-001", first=1, last=10**15)
    boxes = [dict(span, box="B-002", first=2), dict(span, box="B-001", last=1)]
    result = audit(dict(data, manifest=[span], boxes=boxes))
    assert result["decision"] == "READY_FOR_REVIEW"
    assert result["totals"] == dict(
        required=10**15, claimed=10**15, missing=0, extra_in_range=0, outside_claims=0
    )
    assert result["series"][0]["findings"] == []


def test_overlap_outside_and_inside():
    span = dict(series="S-001", first=3, last=3)
    boxes = [dict(span, first=1, box=b) for b in ("B-003", "B-001", "B-002")]
    row = audit(dict(data, manifest=[span], boxes=boxes))["series"][0]
    assert row["outside_claims"] == 6 and row["extra_in_range"] == 2
    assert row["findings"][0] == dict(
        first=1,
        last=2,
        flags=["overlap", "outside_manifest"],
        boxes=["B-001", "B-002", "B-003"],
    )
    assert row["findings"][1]["flags"] == ["overlap"]


def test_no_boxes():
    result = audit(dict(data, boxes=[]))
    assert result["decision"] == "HOLD"
    assert result["totals"]["missing"] == result["totals"]["required"] == 39


def test_invalid_batches():
    m, b = data["manifest"][0], data["boxes"][0]
    for bad in [
        None,
        {},
        dict(data, extra=1),
        dict(data, manifest=[]),
        dict(data, boxes=None),
        dict(data, from_dept=data["to_dept"]),
        dict(data, to_dept="D-١٢"),
        dict(data, manifest=[m, m]),
        dict(data, boxes=[b, dict(b, series="S-999")]),
        dict(data, boxes=[None]),
        dict(data, manifest=[dict(m, unknown=1)]),
    ]:
        with pytest.raises(ValueError):
            audit(bad)
    for change in [
        dict(first=True),
        dict(last=False),
        dict(first=0),
        dict(last=1),
        dict(first=1.0),
        dict(series="S-01"),
        dict(box="B-1234"),
    ]:
        with pytest.raises(ValueError):
            audit(dict(data, boxes=[dict(b, **change)]))


def test_loop_artifacts_match_trace_shape():
    import yaml

    loop = yaml.safe_load((ROOT / "Loopfile.yaml").read_text(encoding="utf-8"))
    trace = json.loads((ROOT / "expected/trace.json").read_text(encoding="utf-8"))
    assert trace["loopfile"] == loop["name"]
    expected = [(s["id"], s["produces"]) for s in loop["STEPS"]]
    steps = [(s["id"], s["artifacts"]) for s in trace["steps"] if s["status"] == "ok"]
    assert trace["iterations"] >= 1
    assert steps == expected * trace["iterations"]
