"""Exercise the lot trace through the reference engine and real file checks."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from infini.engine import run
from infini.parse import parse_file

LOOP = Path(__file__).resolve().parents[2] / "loops" / "lot-trace"


@pytest.fixture
def case(tmp_path):
    shutil.copy(LOOP / "lots.py", tmp_path)
    shutil.copy(LOOP / "fixtures/snapshot.json", tmp_path)
    return tmp_path


def prepare(case):
    subprocess.run([sys.executable, "lots.py", "prepare"], cwd=case, check=True)


def verify(case):
    trace = run(
        parse_file(LOOP / "Loopfile.yaml"),
        working_dir=case,
        output_dir=case / "run",
        verbose=False,
    )
    return trace


def test_diamond_once_per_shipment_and_equal_quantity_swap(case):
    prepare(case)
    review = json.loads((case / "review.json").read_text())
    source = json.loads((case / "snapshot.json").read_text())["shipments"]
    assert review == {key: source[key] for key in ("S1", "S2", "S4")}
    trace = verify(case)
    assert all(step.status == "ok" for step in trace.steps)
    assert {
        "loopfile": trace.loopfile,
        "iterations": trace.iterations,
        "steps": [step.id for step in trace.steps],
        "verifications": [v.status for v in trace.verifications],
        "outcome": trace.outcome,
    } == json.loads((LOOP / "expected/trace.json").read_text())

    del review["S2"]
    review["S3"] = source["S3"]
    (case / "review.json").write_text(json.dumps(review))
    trace = verify(case)
    assert trace.outcome == "unverified"
    assert [v.status for v in trace.verifications] == ["pass", "pass", "fail"]


@pytest.mark.parametrize(
    "filename,edit",
    [
        ("scope", lambda s: s.pop("kit-b")),
        ("scope", lambda s: s.update(bundle="box-2")),
        ("scope", lambda s: s.update(bundle="kit-c")),
        ("review", lambda r: r["S1"].update(units=8.0)),
        ("review", lambda r: r["S1"].update(destination="York")),
        ("review", lambda r: r.update(S5=r["S2"])),
        ("snapshot", lambda s: s["parents"].update(bundle=["unknown"])),
        ("snapshot", lambda s: s["parents"].update(bundle=["bundle"])),
        ("snapshot", lambda s: s["shipments"]["S1"].update(units=True)),
    ],
)
def test_invalid_evidence_stops_verification(case, filename, edit):
    prepare(case)
    path = case / f"{filename}.json"
    data = json.loads(path.read_text())
    edit(data)
    path.write_text(json.dumps(data))
    assert verify(case).outcome == "unverified"


def test_duplicate_shipment_id(case):
    prepare(case)
    path = case / "review.json"
    path.write_text('{"S1": {},' + path.read_text()[1:])
    assert verify(case).outcome == "unverified"


def test_flag_intermediate_lot_and_empty_queue(case):
    path = case / "snapshot.json"
    data = json.loads(path.read_text())
    data["flagged"] = "kit-a"
    data["shipments"] = {"S3": data["shipments"]["S3"]}
    path.write_text(json.dumps(data))
    prepare(case)
    assert json.loads((case / "review.json").read_text()) == {}
    assert json.loads((case / "scope.json").read_text()) == {
        "kit-a": None,
        "bundle": "kit-a",
    }
    assert verify(case).outcome == "verified"
