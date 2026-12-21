"""Exercise the enterprise receiving example against the reference engine."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from infini.engine import run
from infini.parse import parse_file

LOOP = Path(__file__).resolve().parents[2] / "loops" / "receiving"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def batch():
    return read(LOOP / "fixtures" / "shipment.json")


def materialize(batch, tmp_path, *, error=None):
    shipment = tmp_path / "input.json"
    shipment.write_text(json.dumps(batch), encoding="utf-8")
    output = tmp_path / "artifacts"
    process = subprocess.run(
        [sys.executable, str(LOOP / "reconcile.py"), str(shipment), str(output)],
        text=True,
        capture_output=True,
        cwd=tmp_path,
        check=False,
    )
    if error:
        assert process.returncode != 0 and error in process.stderr
        assert not output.exists()
    else:
        assert process.returncode == 0, process.stderr
    return output


def test_offsetting_errors_and_real_artifact_checks(batch, tmp_path):
    output = materialize(batch, tmp_path)
    assert (
        len(read(output / "scans.json")) == 4
    )  # same event counter on two devices, plus one retry
    assert read(output / "lines.json")[-1]["received"] == 6
    assert read(output / "review.json") == read(LOOP / "expected" / "review.json")

    loop = parse_file(LOOP / "Loopfile.yaml")
    trace = run(loop, tmp_path / "trace", working_dir=output, mock=True, verbose=False)
    assert {
        "outcome": trace.outcome,
        "steps": [[s.id, s.action, s.status, s.artifacts] for s in trace.steps],
        "verifications": [[v.check, v.status] for v in trace.verifications],
    } == read(LOOP / "expected" / "trace.json")

    (output / "review.json").write_text("{", encoding="utf-8")
    broken = run(
        loop, tmp_path / "broken", working_dir=output, mock=True, verbose=False
    )
    assert broken.outcome != "verified"


def test_balanced_lines_need_no_review(batch, tmp_path):
    batch["scans"][0]["qty"] = batch["scans"][1]["qty"] = 10
    output = materialize(batch, tmp_path)
    assert read(output / "review.json") == {"status": "matched", "exceptions": []}


def test_wrong_sku_exposes_both_sides_of_shortage(batch, tmp_path):
    batch["scans"][0]["qty"] = batch["scans"][1]["qty"] = 10
    batch["scans"][3]["sku"] = "BOX"
    report = read(materialize(batch, tmp_path) / "review.json")
    assert [(row["sku"], row["receiving_delta"]) for row in report["exceptions"]] == [
        ("BOX", 3),
        ("TAPE", -3),
    ]


def test_conflicting_copy_of_scan_stops_before_output(batch, tmp_path):
    batch["scans"][-1]["qty"] = 9
    materialize(batch, tmp_path, error="conflicting copies")


def test_duplicate_allocation_stops_before_output(batch, tmp_path):
    batch["plan"].append(dict(batch["plan"][0]))
    materialize(batch, tmp_path, error="duplicate store allocation")


@pytest.mark.parametrize("qty", [True, 0, -3, 2.5, "3"])
def test_invalid_quantity_stops_before_output(batch, tmp_path, qty):
    batch["scans"][1]["qty"] = qty
    materialize(batch, tmp_path, error="invalid scans row")


def test_loading_shortage_even_when_all_loaded_units_arrive(batch, tmp_path):
    batch["plan"][-1]["qty"] = 8
    batch["loaded"][-1]["qty"] = 2
    batch["loaded"].append(dict(batch["loaded"][-1], qty=4))
    report = read(materialize(batch, tmp_path) / "review.json")
    tape = next(row for row in report["exceptions"] if row["sku"] == "TAPE")
    assert (tape["loading_delta"], tape["receiving_delta"]) == (-2, 0)


def test_out_of_order_events_are_repeatable(batch, tmp_path):
    original = materialize(batch, tmp_path)
    other = tmp_path / "again"
    other.mkdir()
    for rows in batch.values():
        rows.reverse()
    repeated = materialize(batch, other)
    for name in ("scans.json", "lines.json", "review.json"):
        assert (original / name).read_bytes() == (repeated / name).read_bytes()
