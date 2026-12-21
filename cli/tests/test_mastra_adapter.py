"""The Python-only cases run without Node. Integration cases execute @mastra/core."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner
from infini.cli import cli
from infini.mastra import WORKER, MastraAdapter
from infini.parse import ParseError, parse_file
from infini.trace import load_trace

ADAPTER = WORKER.parent
RELEASE = ADAPTER / "examples/release-loop.yaml"
SUITE = ADAPTER.parents[1] / "tests/conformance"
needs_mastra = pytest.mark.skipif(
    not shutil.which("node") or not (ADAPTER / "node_modules/@mastra/core").is_dir(),
    reason="run npm ci --ignore-scripts --prefix adapters/mastra for workflow tests",
)


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("id: license", "id: manifest", "duplicate"),
        ("[license, runtime]", "[missing]", "missing dependencies"),
        ("[license, runtime]", "[publish]", "cycle"),
        ("uses: build", "uses: ghost", "unknown agent"),
    ],
)
def test_bad_graph_fails_before_launch(old, new, reason):
    with pytest.raises(ParseError, match=reason):
        MastraAdapter().parse(RELEASE.read_text().replace(old, new))


@pytest.mark.parametrize("flag", ["--live", "--plan"])
def test_no_implicit_fallback(flag):
    result = CliRunner().invoke(cli, ["run", str(RELEASE), "--engine", "mastra", flag])
    assert result.exit_code == 1
    assert "Mastra supports --mock" in result.output


def test_missing_runtime_is_not_certified(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("infini.mastra.shutil.which", lambda _: None)
    result = CliRunner().invoke(cli, ["certify", str(ADAPTER), "--mock", "-o", "reports"])
    assert result.exit_code == 1, result.output
    report = json.loads(Path("reports/mastra.json").read_text())
    assert report["engine"] == "mastra"
    assert report["conformance_results"]
    assert all(row["status"] == "fail" for row in report["conformance_results"])


@needs_mastra
def test_parallel_join_and_signed_inspection(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    result = CliRunner().invoke(
        cli,
        ["run", str(RELEASE), "--engine", "mastra", "--mock", "--sign", "--otel", "-o", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    trace = MastraAdapter().inspect(tmp_path)
    assert trace.engine["type"] == "mastra"
    assert trace.outcome == "verified"
    assert (tmp_path / "otel-trace.json").is_file()
    assert [trace.steps[0].id, trace.steps[-1].id] == ["manifest", "publish"]
    assert {s.id for s in trace.steps[1:-1]} == {"license", "runtime"}
    assert len({s.extensions["mastra"]["run_id"] for s in trace.steps}) == 1
    assert trace.steps[-1].extensions["mastra"]["receipt"]["inputs"] == ["license.json", "runtime.json"]
    path = tmp_path / "run.json"
    data = load_trace(path)
    data["outcome"] = "unverified"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        MastraAdapter().inspect(tmp_path)


@needs_mastra
@pytest.mark.parametrize("unit", ["tokens", "minutes", "dollars"])
def test_hard_budget_stops_before_spend(unit, tmp_path):
    lf = parse_file(RELEASE)
    setattr(lf.budget, unit, 1 if unit == "tokens" else 0.00001)
    trace = MastraAdapter().run(lf, tmp_path)
    assert trace.outcome == "budget_exceeded"
    assert trace.extensions["mastra"]["stopped"] == {"step": "manifest", "unit": unit}
    assert not trace.steps and not trace.verifications
    assert not any(trace.budget.values())


@needs_mastra
def test_inputs_and_failures_are_local_to_iteration(tmp_path):
    lf = parse_file(RELEASE)
    lf.verify.syntactic = ["absent.json:exists", "report.json:valid_json"]
    trace = MastraAdapter().run(lf, tmp_path)
    assert trace.iterations == 1 and trace.outcome == "unverified"
    assert [v.status for v in trace.verifications] == ["fail", "pass"]
    assert not (tmp_path / "report.json").exists()


@needs_mastra
def test_real_package_checks(tmp_path):
    lf = parse_file(ADAPTER / "examples/package-loop.yaml")
    assert MastraAdapter().run(lf, tmp_path, working_dir=ADAPTER).outcome == "verified"
    assert MastraAdapter().run(lf, tmp_path, working_dir=tmp_path).outcome == "unverified"


@needs_mastra
@pytest.mark.parametrize("command", ["certify", "conformance"])
def test_conformance_reaches_mastra(command, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    args = [str(ADAPTER)] if command == "certify" else [str(SUITE), "--engine", "mastra"]
    result = CliRunner().invoke(cli, [command, *args, "--mock"])
    assert result.exit_code == 0, result.output
    root = Path("runs/certify/mastra" if command == "certify" else "runs/conformance")
    cases = list(SUITE.glob("*/expected.json"))
    assert cases
    for case in cases:
        expected = json.loads(case.read_text())
        data = load_trace(root / case.parent.name / "run.json")
        assert data["engine"]["type"] == "mastra"
        assert data["outcome"] == expected["expected_outcome"]
        assert len(data["steps"]) == expected["expected_steps"]
        assert expected["min_iterations"] <= data["iterations"] <= expected["max_iterations"]
        assert len(data["verifications"]) == sum(expected["expected_verifications"].values())
        assert all(s["extensions"]["mastra"]["run_id"] for s in data["steps"])


@needs_mastra
def test_budget_is_shared_across_iterations_and_branches(tmp_path):
    lf = parse_file(RELEASE)
    first = MastraAdapter().run(lf, tmp_path)
    lf.verify.syntactic = ["missing.json:exists"]
    lf.stop_when = ["iterations>=2"]
    lf.budget.tokens = first.budget["spent_tokens"]
    second = MastraAdapter().run(lf, tmp_path)
    assert second.outcome == "budget_exceeded"
    assert second.budget == first.budget
    assert second.iterations == 2 and len(second.steps) == len(first.steps)

    lf.budget.tokens -= 1
    third = MastraAdapter().run(lf, tmp_path)
    assert third.outcome == "budget_exceeded"
    assert third.extensions["mastra"]["stopped"]["step"] == "publish"
    assert len(third.steps) == 3 and not third.verifications
