"""Check the executed backend independently of the label written to the trace."""

import importlib
import json
import runpy
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from infini import engine
from infini.certify import certify
from infini.cli import cli
from infini.mock import MockResult
from infini.parse import parse_file

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "adapters" / "openai-agents"
SUITE = ROOT / "tests" / "conformance"
SIMPLE = SUITE / "simple-loop" / "Loopfile.yaml"


def test_missing_extra_is_actionable_and_reference_still_runs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(sys.modules, "infini.openai_agents", None)
    result = CliRunner().invoke(cli, ["run", str(SIMPLE), "--engine", "openai-agents"])
    assert result.exit_code == 1
    assert "infini-cli[openai-agents]" in result.output
    assert not (tmp_path / "runs/latest/run.json").exists()
    trace = engine.runner_for("infini", True)(
        parse_file(SIMPLE), output_dir=tmp_path, deterministic=True, verbose=False
    )
    assert trace.engine["type"] == "infini-reference"


def test_live_rejected_before_provider_or_telemetry(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(
        cli, ["run", str(SIMPLE), "--engine", "openai-agents", "--live"]
    )
    assert result.exit_code == 1
    assert "local --mock" in result.output
    assert not (tmp_path / "runs/latest/run.json").exists()


def test_cannot_certify_sdk_manifest_with_the_reference(tmp_path):
    with pytest.raises(engine.AdapterError, match="matching"):
        certify(ADAPTER, engine="infini", output_dir=tmp_path)


@pytest.fixture
def sdk(tmp_path, monkeypatch):
    pytest.importorskip("agents")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    module = importlib.import_module("infini.openai_agents")
    calls = []
    run = module.Runner.run_sync

    def observe(agent, prompt, **options):
        assert options["run_config"].tracing_disabled
        assert not options["run_config"].trace_include_sensitive_data
        assert options["max_turns"] == 1
        calls.append((agent.name, json.loads(prompt)))
        return run(agent, prompt, **options)

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected reference executor or telemetry")

    monkeypatch.setattr(module.Runner, "run_sync", staticmethod(observe))
    monkeypatch.setattr(engine, "_execute_step", forbidden)
    monkeypatch.setattr("infini.cli.emit_run_telemetry", forbidden)
    return module.OpenAIAgentsAdapter, calls


def test_cli_uses_real_runner_and_its_structured_result(sdk, tmp_path):
    adapter, calls = sdk
    result = CliRunner().invoke(
        cli, ["run", str(SIMPLE), "--engine", "openai-agents", "--mock", "-o", "out"]
    )
    assert result.exit_code == 0, result.output
    data = adapter.inspect(tmp_path / "out")
    assert data.engine == {"type": "openai-agents", "version": adapter.version}
    assert calls[0][0] == "builder"
    assert calls[0][1]["action"] == "write_greeting"
    assert data.steps[0].artifacts == ["greeting.txt"]


def test_retry_uses_the_same_backend_and_records_the_reply(sdk, tmp_path):
    adapter, calls = sdk
    lf = parse_file(SUITE / "retry-loop" / "Loopfile.yaml")

    def answer(*, retry_attempt, **kwargs):
        return MockResult(
            ["receipt.txt"],
            0.01,
            0.05,
            3,
            4,
            status="ok" if retry_attempt else "failed",
            retry_attempt=retry_attempt or None,
        )

    result = adapter(answer).run(
        lf, output_dir=tmp_path, deterministic=True, verbose=False
    )
    assert [p["retry_attempt"] for _, p in calls] == [0, 1]
    assert result.steps[0].retry_attempt == 1
    assert result.steps[0].artifacts == ["receipt.txt"]
    assert result.steps[0].status == "ok"


def test_early_stop_persists_adapter_identity(sdk, tmp_path):
    adapter, calls = sdk
    lf = parse_file(SIMPLE)
    lf.budget.tokens = 1
    result = adapter().run(lf, output_dir=tmp_path, verbose=False)
    assert len(calls) == 1
    assert result.outcome == "budget_exceeded"
    assert adapter.inspect(tmp_path).engine["type"] == adapter.name


def test_local_packing_example_checks_real_files(sdk, tmp_path):
    adapter, calls = sdk
    demo = runpy.run_path(str(ADAPTER / "packing" / "check.py"))
    result = demo["reconcile"](tmp_path)
    assert result == {"missing": {"mug": 1}, "surplus": {"cup": 1}}
    assert [name for name, _ in calls] == ["packer", "checker"]
    checks = adapter.inspect(tmp_path).verifications
    assert len(checks) == 2
    assert all(row.detail.startswith("valid JSON") for row in checks)


@pytest.mark.parametrize("command", ["conformance", "certify"])
def test_every_fixture_runs_through_sdk(command, sdk, tmp_path):
    adapter, calls = sdk
    if command == "certify":
        args = ["certify", str(ADAPTER), "--mock", "-o", "reports"]
        traces = tmp_path / "runs" / command / adapter.name
    else:
        args = ["conformance", str(SUITE), "--engine", adapter.name, "--mock"]
        traces = tmp_path / "runs" / command
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0, result.output
    fixtures = {f.parent.name for f in SUITE.glob("*/Loopfile.yaml")}
    assert fixtures
    assert {p["loopfile_name"] for _, p in calls} == {
        parse_file(SUITE / name / "Loopfile.yaml").name for name in fixtures
    }
    for name in fixtures:
        data = adapter.inspect(traces / name)
        assert data.engine["type"] == adapter.name
        assert data.outcome == "verified"
    if command == "certify":
        report = json.loads((tmp_path / "reports/openai-agents.json").read_text())
        assert report["engine"] == adapter.name
        assert {r["status"] for r in report["conformance_results"]} == {"pass"}


def test_signed_inspection_and_otel_export(sdk, tmp_path):
    from infini.crypto import generate_keypair, sign_trace_dict

    adapter, _ = sdk
    result = CliRunner().invoke(
        cli,
        [
            "run",
            str(SIMPLE),
            "--engine",
            adapter.name,
            "--mock",
            "--otel",
            "-o",
            "export",
        ],
    )
    assert result.exit_code == 0, result.output
    output = tmp_path / "export"
    assert json.loads((output / "otel-trace.json").read_text())["resourceSpans"]
    key, _ = generate_keypair()
    path = output / "run.json"
    signed, _, public = sign_trace_dict(json.loads(path.read_text()), secret_key=key)
    path.write_text(json.dumps(signed))
    assert adapter.inspect(output, expected_pubkey_hex=public).steps[0].id == "s1"


def test_adapter_cannot_silently_downgrade_to_live(sdk, tmp_path):
    adapter, calls = sdk
    with pytest.raises(ValueError, match="local --mock"):
        adapter().run(parse_file(SIMPLE), mock=False, output_dir=tmp_path)
    assert calls == []
