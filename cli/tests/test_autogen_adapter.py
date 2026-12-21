"""Test the AutoGen adapter (mock execution only)."""
import json
import sys
from pathlib import Path

import pytest

repo_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(repo_root / "adapters" / "autogen"))

from autogen_adapter import AutoGenAdapter
from infini.parse import parse_file

EXAMPLE = repo_root / "adapters" / "autogen" / "examples" / "research-loop.yaml"


def test_autogen_adapter_parses_example():
    lf = AutoGenAdapter().parse(EXAMPLE.read_text())
    assert lf.name == "autogen-research-loop"
    assert len(lf.steps) == 3


def test_autogen_adapter_mock_run_writes_trace(tmp_path):
    lf = parse_file(str(EXAMPLE))
    trace = AutoGenAdapter().run(lf, mock=True, output_dir=tmp_path, verbose=False)
    assert trace.outcome == "verified"
    assert trace.engine["type"] == "autogen"
    data = json.loads((tmp_path / "run.json").read_text())
    assert data["outcome"] == "verified"
    assert [s["id"] for s in data["steps"]] == ["s1", "s2", "s3"]
    assert data["provenance"]["adapter"] == "autogen"


def test_autogen_adapter_mock_is_deterministic(tmp_path):
    lf = parse_file(str(EXAMPLE))
    a = AutoGenAdapter().run(lf, mock=True, output_dir=tmp_path / "a", verbose=False)
    b = AutoGenAdapter().run(lf, mock=True, output_dir=tmp_path / "b", verbose=False)
    assert a.budget == b.budget


def test_autogen_adapter_live_fails_closed(tmp_path):
    lf = parse_file(str(EXAMPLE))
    with pytest.raises((RuntimeError, NotImplementedError)):
        AutoGenAdapter().run(lf, mock=False, output_dir=tmp_path, verbose=False)


def test_cli_engine_autogen_mock(tmp_path):
    from click.testing import CliRunner
    from infini.cli import cli

    result = CliRunner().invoke(
        cli, ["run", str(EXAMPLE), "--engine", "autogen", "--mock", "-o", str(tmp_path), "-q"]
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "run.json").exists()
