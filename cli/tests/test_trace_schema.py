"""Test that freshly generated run.json matches docs/trace-schema.md top-level keys."""
from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from infini.cli import cli

DOCUMENTED_TOP_LEVEL_KEYS = {
    "loopfile",
    "loopfile_hash",
    "engine",
    "started_at",
    "ended_at",
    "iterations",
    "steps",
    "verifications",
    "budget",
    "outcome",
    "lessons",
    "provenance",
    "extensions",
    "replay_of",
    "replay_from_step",
    "settlement",
}


def test_run_json_matches_documented_schema(tmp_path):
    """Running examples/quickstart.yaml produces a run.json with all documented top-level keys."""
    repo_root = Path(__file__).resolve().parents[2]
    quickstart = repo_root / "examples" / "quickstart.yaml"
    out_dir = tmp_path / "run-out"

    runner = CliRunner()
    result = runner.invoke(cli, ["run", str(quickstart), "--mock", "-o", str(out_dir)])
    assert result.exit_code == 0, result.output

    trace_path = out_dir / "run.json"
    assert trace_path.is_file()
    data = json.loads(trace_path.read_text(encoding="utf-8"))

    assert DOCUMENTED_TOP_LEVEL_KEYS.issubset(data.keys())
    assert isinstance(data["loopfile"], str)
    assert isinstance(data["iterations"], int)
    assert isinstance(data["steps"], list) and len(data["steps"]) >= 1
    assert isinstance(data["verifications"], list)
    assert isinstance(data["budget"], dict)
    assert isinstance(data["provenance"], dict)
    assert isinstance(data["extensions"], dict)
    assert "loop_brakes" in data["extensions"]
