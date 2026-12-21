"""Exercise the optional AutoGen transport and guard against reference-only checks."""

import json
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from infini import engine
from infini.certify import certify
from infini.cli import cli
from infini.conformance import run_conformance
from infini.parse import ParseError, parse_file

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "adapters" / "autogen"
EXAMPLE = ADAPTER / "examples" / "release-loop.yaml"


@pytest.fixture
def routes(monkeypatch):
    core = pytest.importorskip("autogen_core")
    sent = []
    send = core.SingleThreadedAgentRuntime.send_message

    async def record(runtime, message, recipient, **kwargs):
        sent.append((recipient.key, message.step_id, message.retry_attempt))
        return await send(runtime, message, recipient, **kwargs)

    monkeypatch.setattr(core.SingleThreadedAgentRuntime, "send_message", record)
    return sent


def test_routes_and_saves_cli_results(tmp_path, monkeypatch, routes):
    from infini.memory import search_lessons

    monkeypatch.setenv("INFINI_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr("infini.cli.emit_run_telemetry", lambda *args: None)
    dest = tmp_path / "trace"
    result = CliRunner().invoke(
        cli,
        [
            "run",
            str(EXAMPLE),
            "--engine",
            "autogen",
            "--mock",
            "--otel",
            "-o",
            str(dest),
        ],
    )
    assert result.exit_code == 0, result.output
    assert routes == [("editor", "draft", 0), ("reviewer", "review", 0)]
    trace = json.loads((dest / "run.json").read_text())
    assert trace["engine"]["type"] == "autogen"
    assert trace["outcome"] == "verified"
    assert (dest / "otel-trace.json").is_file()
    assert search_lessons("draft")


def test_dependency_order_and_retry(tmp_path, monkeypatch, routes):
    loop = parse_file(EXAMPLE)
    loop.steps.reverse()
    original = engine.mock_execute

    def flaky(**kwargs):
        result = original(**kwargs)
        if kwargs["step_id"] == "draft" and not kwargs["retry_attempt"]:
            result.status = "failed"
        return result

    monkeypatch.setattr(engine, "mock_execute", flaky)
    trace = engine.run(loop, tmp_path, engine="autogen")
    assert routes == [
        ("editor", "draft", 0),
        ("editor", "draft", 1),
        ("reviewer", "review", 0),
    ]
    assert trace.steps[0].retry_attempt == 1
    assert loop.steps[0].id == "review"


def test_budget_stops_dispatch_and_closes_runtime(tmp_path, monkeypatch, routes):
    from autogen_core import SingleThreadedAgentRuntime

    closed = []
    close = SingleThreadedAgentRuntime.close

    async def record(runtime):
        await close(runtime)
        closed.append(runtime)

    monkeypatch.setattr(SingleThreadedAgentRuntime, "close", record)
    loop = parse_file(EXAMPLE)
    loop.budget.tokens = 1
    trace = engine.run(loop, tmp_path, engine="autogen")
    assert trace.outcome == "budget_exceeded"
    assert trace.extensions["loop_brakes"]["tripped"]["brake"] == "max_tokens"
    assert len(closed) == len(routes) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("uses", "missing"),
        ("depends_on", ["unknown"]),
        ("depends_on", ["review"]),
        ("id", "review"),
    ],
)
def test_rejects_invalid_routes(tmp_path, routes, field, value):
    loop = parse_file(EXAMPLE)
    setattr(loop.steps[0], field, value)
    with pytest.raises(engine.EngineUnavailable):
        engine.run(loop, tmp_path, engine="autogen")
    assert routes == []
    assert not (tmp_path / "run.json").exists()


def test_schema_validation(routes):
    from infini.autogen_adapter import AutoGenAdapter

    assert AutoGenAdapter.parse(EXAMPLE.read_text()).name == "release-review"
    with pytest.raises(ParseError):
        AutoGenAdapter.parse("STEPS: []")


def test_optional_dependency_is_lazy(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "autogen_core", None)
    monkeypatch.delitem(sys.modules, "infini.autogen_adapter", raising=False)
    loop = parse_file(EXAMPLE)
    with pytest.raises(engine.EngineUnavailable, match="install|Install"):
        engine.run(loop, tmp_path, engine="autogen")
    assert engine.run(loop, tmp_path).engine["type"] == "infini-reference"


@pytest.mark.parametrize("option", ["--live", "--plan"])
def test_rejects_other_runners(tmp_path, monkeypatch, option):
    monkeypatch.setenv("INFINI_DB_PATH", str(tmp_path / "test.db"))
    result = CliRunner().invoke(
        cli,
        [
            "run",
            str(EXAMPLE),
            "--engine",
            "autogen",
            option,
            "-o",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 2
    assert "requires --mock" in result.output
    assert not (tmp_path / "run.json").exists()


def test_both_checks_reach_autogen(tmp_path, monkeypatch, routes):
    monkeypatch.chdir(tmp_path)
    suite = ROOT / "tests" / "conformance"
    cases = {p.parent.name for p in suite.glob("*/Loopfile.yaml")}
    assert cases and run_conformance(suite, engine="autogen") == 0
    assert routes
    routes.clear()
    report = certify(ADAPTER, output_dir=tmp_path)
    assert report.engine == "autogen" and routes
    assert {
        c.test_name for c in report.conformance_results if c.status == "pass"
    } == cases
    for folder in (tmp_path / "runs/conformance", tmp_path / "runs/certify/autogen"):
        for case in cases:
            trace = json.loads((folder / case / "run.json").read_text())
            assert trace["engine"]["type"] == "autogen"
