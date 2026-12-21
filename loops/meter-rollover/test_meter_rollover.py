"""Offline checks for this loop. No model or service calls."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from meter_rollover import audit

ROOT = Path(__file__).parent
data = json.loads((ROOT / "fixtures/input.json").read_text(encoding="utf-8"))


def test_checked_in_report():
    expected = (ROOT / "expected/report.json").read_text(encoding="utf-8")
    assert audit(data) == json.loads(expected)


def _case(points, resets=None):
    return dict(
        data,
        modulus_L=100,
        max_flow_L_per_min=60,
        readings=[dict(t_s=t, counter_L=v) for t, v in points],
        resets=[] if resets is None else resets,
    )


def test_fixture():
    original = deepcopy(data)
    result = audit(data)
    assert data == original
    assert (result["status"], result["total_L"], result["resolved_subtotal_L"]) == (
        "inconsistent",
        None,
        100,
    )
    assert (result["resolved_legs"], result["unresolved_legs"]) == (3, 3)
    legs = result["legs"]
    assert [x["kind"] for x in legs] == [
        "single_wrap",
        "direct",
        "missing_reset_read",
        "direct",
        "ambiguous_wraps",
        "impossible_jump",
    ]
    assert [x["limit_L"] for x in legs] == [30, 62, 40, 10, 10000, 50]
    assert legs[2]["choices_L"] == dict(first=0, last=40, step=1)
    assert legs[2]["reset_id_at_end"] == "WO-47"
    assert legs[4]["choices_L"] == dict(first=0, last=10000, step=10000)
    assert (legs[5]["minimum_required_L"], legs[5]["excess_L"]) == (80, 30)


def test_resolved_multiple_resets():
    resets = [
        dict(reset_id="A", t_s=5, before_L=2, after_L=0),
        dict(reset_id="B", t_s=9, before_L=3, after_L=0),
    ]
    result = audit(_case([(0, 97), (12, 3), (15, 3)], resets))
    assert result["status"] == "resolved" and result["total_L"] == 11
    assert [x["volume_L"] for x in result["legs"]] == [5, 3, 3, 0]
    assert result["unresolved_legs"] == 0


def test_candidate_boundaries():
    assert audit(_case([(0, 95), (109, 5)]))["total_L"] == 10
    result = audit(_case([(0, 95), (310, 5)]))
    assert result["total_L"] is None and result["status"] == "ambiguous"
    assert result["legs"][0]["choices_L"] == dict(first=10, last=310, step=100)
    assert audit(_case([(0, 95), (9, 5)]))["legs"][0]["excess_L"] == 1


def test_zero_ceiling_missing_read():
    case = _case(
        [(0, 7), (2, 0)], [dict(reset_id="R", t_s=1, before_L=None, after_L=0)]
    )
    assert audit(dict(case, max_flow_L_per_min=1))["total_L"] == 0


def test_invalid_inputs():
    reset = dict(reset_id="R", t_s=2, before_L=None, after_L=0)
    case = _case([(0, 1), (4, 3)], [reset])
    for patch in [
        dict(meter_id=" "),
        dict(modulus_L=True),
        dict(max_flow_L_per_min=0),
        dict(reset_log_complete=1),
        dict(readings=[]),
        dict(resets=[reset, reset]),
        dict(resets=[dict(reset, after_L=1)]),
        dict(resets=[dict(reset, t_s=4)]),
    ]:
        with pytest.raises(ValueError):
            audit(dict(case, **patch))
    for points in [
        [(0, 1), (0, 2)],
        [(0, 100), (1, 0)],
        [(0, False), (1, 2)],
        [(0, 1), (2.5, 2)],
    ]:
        with pytest.raises(ValueError):
            audit(_case(points))


def test_loop_artifacts_match_trace_shape():
    import yaml

    loop = yaml.safe_load((ROOT / "Loopfile.yaml").read_text(encoding="utf-8"))
    trace = json.loads((ROOT / "expected/trace.json").read_text(encoding="utf-8"))
    assert trace["loopfile"] == loop["name"]
    expected = [(s["id"], s["produces"]) for s in loop["STEPS"]]
    steps = [(s["id"], s["artifacts"]) for s in trace["steps"] if s["status"] == "ok"]
    assert trace["iterations"] >= 1
    assert steps == expected * trace["iterations"]
