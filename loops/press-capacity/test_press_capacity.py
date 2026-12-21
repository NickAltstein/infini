"""Offline checks for this loop. No model or service calls."""

import json
from pathlib import Path

import pytest

from press_capacity import audit

ROOT = Path(__file__).parent
data = json.loads((ROOT / "fixtures/input.json").read_text(encoding="utf-8"))


def test_checked_in_report():
    expected = (ROOT / "expected/report.json").read_text(encoding="utf-8")
    assert audit(data) == json.loads(expected)


def test_fragmentation_defeats_pooled_minutes():
    result = audit(data)
    assert (result["available_minutes"] - 30) // 12 == 19
    assert result["status"] == "shortfall"
    assert (result["attainable_units"], result["shortfall_units"]) == (17, 2)
    assert result["setup_window"] == [560, 590]
    assert [w["units"] for w in result["windows"]] == [0, 5, 7, 5]
    assert result["shift_minutes"] == sum(
        result[k]
        for k in (
            "downtime_minutes",
            "setup_minutes_used",
            "production_minutes",
            "idle_minutes",
        )
    )


def test_maintenance_union_and_clipping():
    result = audit(data)
    assert result["downtime"] == [
        [480, 490],
        [508, 560],
        [650, 720],
        [780, 805],
        [900, 935],
        [1000, 1020],
    ]
    assert result["downtime_minutes"] == 212
    changed = dict(
        data, maintenance=list(reversed(data["maintenance"])) + [[525, 550], [740, 760]]
    )
    assert audit(changed) == result


def test_negative_control_no_maintenance():
    result = audit(dict(data, maintenance=[]))
    assert result["status"] == "feasible"
    assert result["downtime_minutes"] == result["shortfall_units"] == 0
    assert result["attainable_units"] == 37
    assert result["setup_minutes_used"] == 30


def test_exact_recovery_without_second_setup():
    result = audit(dict(data, shifts=data["shifts"] + [[1080, 1104]]))
    assert (
        result["status"],
        result["attainable_units"],
        result["shortfall_units"],
    ) == ("feasible", 19, 0)
    assert sum(w["setup_minutes"] for w in result["windows"]) == 30
    assert result["windows"][-1]["units"] == 2


def test_setup_cannot_be_split():
    result = audit(dict(data, shifts=[[0, 18], [20, 49]], maintenance=[]))
    assert result["status"] == "setup_blocked"
    assert result["setup_window"] is None
    assert result["setup_minutes_used"] == result["attainable_units"] == 0
    assert result["idle_minutes"] == 47
    assert result["shortfall_units"] == 19


def test_exact_setup_fit_preserves_next_window():
    result = audit(
        dict(data, shifts=[[0, 30], [40, 52]], maintenance=[], promised_units=1)
    )
    assert result["setup_window"] == [0, 30]
    assert result["attainable_units"] == 1
    assert result["idle_minutes"] == 0


def test_zero_setup_does_not_join_touching_shifts():
    result = audit(
        dict(data, shifts=[[0, 7], [7, 12]], maintenance=[], setup_minutes=0)
    )
    assert result["setup_window"] is None
    assert result["status"] == "shortfall"
    assert result["attainable_units"] == 0
    assert result["idle_minutes"] == 12


def test_full_shutdown():
    result = audit(dict(data, maintenance=[[0, 2000]]))
    assert result["downtime_minutes"] == 480
    assert result["available_minutes"] == 0
    assert result["windows"] == []
    assert result["status"] == "setup_blocked"


def test_reject_invalid_inputs():
    for patch in (
        {"cycle_minutes": 0},
        {"cycle_minutes": 12.0},
        {"setup_minutes": -1},
        {"promised_units": True},
        {"shifts": []},
        {"shifts": [[0, 10], [9, 20]]},
        {"maintenance": [[8, 8]]},
        {"maintenance": [[7, 3]]},
        {"maintenance": [[False, 10]]},
        {"press_id": " "},
        {"unknown": 1},
    ):
        with pytest.raises(ValueError):
            audit(dict(data, **patch))
    with pytest.raises(ValueError):
        audit({k: v for k, v in data.items() if k != "maintenance"})


def test_loop_artifacts_match_trace_shape():
    import yaml

    loop = yaml.safe_load((ROOT / "Loopfile.yaml").read_text(encoding="utf-8"))
    trace = json.loads((ROOT / "expected/trace.json").read_text(encoding="utf-8"))
    assert trace["loopfile"] == loop["name"]
    expected = [(s["id"], s["produces"]) for s in loop["STEPS"]]
    steps = [(s["id"], s["artifacts"]) for s in trace["steps"] if s["status"] == "ok"]
    assert trace["iterations"] >= 1
    assert steps == expected * trace["iterations"]
