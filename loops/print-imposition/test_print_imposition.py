"""Offline checks for this loop. No model or service calls."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from print_imposition import audit

ROOT = Path(__file__).parent
data = json.loads((ROOT / "fixtures/input.json").read_text(encoding="utf-8"))


def test_checked_in_report():
    expected = (ROOT / "expected/report.json").read_text(encoding="utf-8")
    assert audit(data) == json.loads(expected)


def test_fixture():
    original = deepcopy(data)
    r = audit(data)
    assert data == original
    assert r["decision"] == "HOLD" and r["padded_pages"] == 20
    assert r["missing_pages"] == [15] and r["swapped_page_pairs"] == [[4, 17]]
    assert r["repeated_pages"] == [
        {"page": 6, "slots": ["S3.back.left", "S3.back.right"]}
    ]
    assert r["blank_slots"] == {
        "expected": ["S1.front.left", "S1.back.right"],
        "actual": ["S1.front.left", "S4.front.left"],
    }
    assert [(e["slot"], e["expected"], e["actual"]) for e in r["slot_errors"]] == [
        ("S1.back.right", None, 14),
        ("S2.back.left", 4, 17),
        ("S2.back.right", 17, 4),
        ("S3.back.right", 15, 6),
        ("S4.front.left", 14, None),
    ]


def test_corrected_unordered_plan():
    job = deepcopy(data)
    sheets = job["sheets"]
    sheets[0]["back"][1] = None
    sheets[1]["back"] = [4, 17]
    sheets[2]["back"][1] = 15
    sheets[3]["front"][0] = 14
    sheets.reverse()
    r = audit(job)
    assert r["decision"] == "PASS" and not r["slot_errors"]
    assert r["blank_slots"]["actual"] == r["blank_slots"]["expected"]


def test_single_page():
    job = dict(
        data,
        pdf_pages=1,
        sheets=[{"sheet": 1, "front": [None, 1], "back": [None, None]}],
    )
    assert audit(job)["decision"] == "PASS"


def test_extra_sheet_inventory_and_swap_exclusion():
    sheets = [
        {"sheet": 10, "front": [1, None], "back": [None, None]},
        {"sheet": 1, "front": [1, 8], "back": [2, 7]},
    ]
    r = audit(dict(data, pdf_pages=8, sheets=sheets))
    assert r["missing_sheets"] == [2] and r["extra_sheets"] == [10]
    assert r["missing_pages"] == [3, 4, 5, 6] and not r["swapped_page_pairs"]
    assert r["repeated_pages"] == [
        {"page": 1, "slots": ["S1.front.left", "S10.front.left"]}
    ]
    assert len(r["slot_errors"]) == 2 and r["decision"] == "HOLD"


def test_invalid_jobs():
    s = data["sheets"][0]
    bad = [
        None,
        {},
        dict(data, extra=1),
        dict(data, layout="other"),
        dict(data, pdf_pages=True),
        dict(data, pdf_pages=401),
        dict(data, sheets=[]),
        dict(data, sheets=[s, s]),
    ]
    for change in [
        {"sheet": False},
        {"sheet": 101},
        {"front": [0, 1]},
        {"back": [2, True]},
        {"front": [19, 1]},
        {"back": [2]},
        {"back": (2, None)},
        {"extra": 1},
    ]:
        bad.append(dict(data, sheets=[dict(s, **change)]))
    for job in bad:
        with pytest.raises(ValueError):
            audit(job)


def test_loop_artifacts_match_trace_shape():
    import yaml

    loop = yaml.safe_load((ROOT / "Loopfile.yaml").read_text(encoding="utf-8"))
    trace = json.loads((ROOT / "expected/trace.json").read_text(encoding="utf-8"))
    assert trace["loopfile"] == loop["name"]
    expected = [(s["id"], s["produces"]) for s in loop["STEPS"]]
    steps = [(s["id"], s["artifacts"]) for s in trace["steps"] if s["status"] == "ok"]
    assert trace["iterations"] >= 1
    assert steps == expected * trace["iterations"]
