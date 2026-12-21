"""OpenClaw Gateway transport and CLI routing, with no external model or credentials."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest
from click.testing import CliRunner
from infini import openclaw
from infini.cli import cli
from infini.parse import parse_file

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "adapters/openclaw/examples/gateway-loop.yaml"


def completion(text="A short reply"):
    return {
        "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 16, "completion_tokens": 4, "total_tokens": 20},
    }


@pytest.fixture
def gateway(monkeypatch):
    calls, replies = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, self.headers.get("Authorization"), body))
            status, answer = replies.pop(0) if replies else (500, {"error": "unexpected request"})
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setenv("INFINI_OPENCLAW_PORT", str(server.server_port))
        monkeypatch.setenv("OPENCLAW_GATEWAY_TOKEN", "local-test-token")
        worker = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        try:
            yield calls, replies
        finally:
            server.shutdown()
            worker.join()


def test_cli_live_uses_gateway_and_dependency_output(gateway, tmp_path, monkeypatch):
    calls, replies = gateway
    replies.extend([(200, completion("first draft")), (200, completion("final copy"))])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("infini.cli.emit_run_telemetry", lambda *a: None)
    result = CliRunner().invoke(
        cli, ["run", str(EXAMPLE), "--engine", "openclaw", "--live", "-o", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    assert len(calls) == 2
    for path, auth, body in calls:
        assert path == "/v1/chat/completions"
        assert auth == "Bearer local-test-token"
        assert body["model"] == "openclaw/default"
        assert body["stream"] is False and body["tool_choice"] == "none"
        assert "tools" not in body and "user" not in body
        assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert [call[2]["max_completion_tokens"] for call in calls] == [12000, 11980]
    second = json.loads(calls[1][2]["messages"][-1]["content"])
    assert second["dependencies"] == {"draft": "first draft"}
    raw = (tmp_path / "run.json").read_text()
    assert "local-test-token" not in raw
    trace = json.loads(raw)
    assert trace["engine"]["type"] == "openclaw"
    assert trace["outcome"] == "verified"
    assert trace["budget"]["spent_tokens"] == 40
    assert trace["steps"][1]["extensions"]["openclaw"]["content"] == "final copy"
    assert trace["verifications"][0]["status"] == "pass"


@pytest.mark.parametrize("status,answer", [
    (307, {"error": "sensitive upstream detail"}),
    (503, {"error": "sensitive upstream detail"}),
    (200, {"choices": completion()["choices"]}),
    (200, completion("  ")),
    (200, {**completion(), "usage": {"prompt_tokens": True, "completion_tokens": 0}}),
    (200, {**completion(), "choices": [{"finish_reason": "length", "message": {"content": "cut"}}]}),
])
def test_live_failure_stops_before_dependents(gateway, tmp_path, status, answer):
    calls, replies = gateway
    replies.append((status, answer))
    trace = openclaw.run(parse_file(EXAMPLE), tmp_path, mock=False)
    assert trace.outcome == "error" and len(calls) == 1
    assert [s.status for s in trace.steps] == ["failed"]
    assert not trace.verifications
    raw = (tmp_path / "run.json").read_text()
    assert "sensitive upstream detail" not in raw and "local-test-token" not in raw


def test_token_limit_stops_live_dispatch(gateway, tmp_path):
    calls, replies = gateway
    replies.append((200, completion()))
    loop = parse_file(EXAMPLE)
    loop.stop_when.append("tokens>=20")
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert trace.outcome == "budget_exceeded"
    assert len(calls) == 1 and calls[0][2]["max_completion_tokens"] == 20
    assert trace.budget["spent_tokens"] == 20


def test_missing_config_never_uses_provider_or_mock(tmp_path, monkeypatch):
    monkeypatch.delenv("INFINI_OPENCLAW_PORT", raising=False)
    trace = openclaw.run(parse_file(EXAMPLE), tmp_path, mock=False)
    assert trace.outcome == "error" and not trace.steps
    assert "INFINI_OPENCLAW_PORT" in trace.extensions["openclaw"]["detail"]


def test_invalid_dependency_and_tool_declarations_do_not_call_gateway(gateway, tmp_path):
    calls, _ = gateway
    loop = parse_file(EXAMPLE)
    loop.steps[0].depends_on = ["edit"]
    assert openclaw.run(loop, tmp_path, mock=False).outcome == "error"
    loop.steps[0].depends_on = []
    loop.agents[0].tools = ["browser"]
    assert openclaw.run(loop, tmp_path, mock=False).outcome == "error"
    assert not calls


def test_verification_does_not_silently_pass_missing_files(gateway, tmp_path):
    _, replies = gateway
    replies.extend([(200, completion()), (200, completion())])
    loop = parse_file(EXAMPLE)
    loop.verify.syntactic = ["missing.txt:exists"]
    trace = openclaw.run(loop, tmp_path, mock=False, working_dir=tmp_path)
    assert trace.outcome == "unverified"
    assert trace.verifications[0].status == "fail"


def test_mock_conformance_uses_adapter_without_network(gateway, tmp_path, monkeypatch):
    from infini.conformance import run_conformance

    calls, _ = gateway
    monkeypatch.chdir(tmp_path)
    assert run_conformance(ROOT / "tests/conformance", engine="openclaw", mock=True) == 0
    data = json.loads((tmp_path / "runs/conformance/simple-loop/run.json").read_text())
    assert data["engine"]["type"] == "openclaw"
    assert data["extensions"]["openclaw"]["mode"] == "mock"
    assert not calls


@pytest.mark.parametrize("scores,outcome,checks", [
    (("92", "82"), "verified", ["pass", "pass"]),
    (("89", "99"), "unverified", ["fail", "pass"]),
    (("91", "70"), "unverified", ["pass", "pass"]),
])
def test_semantic_checks_and_mean_share_step_budget(gateway, tmp_path, scores, outcome, checks):
    calls, replies = gateway
    replies.extend((200, completion(text)) for text in ("draft", "edited", *scores))
    loop = parse_file(EXAMPLE)
    loop.verify.semantic = ["judge:correctness>=90", "rubric:readability>=70"]
    loop.verify.confidence_threshold = 85
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert trace.outcome == outcome
    assert [v.status for v in trace.verifications[1:]] == checks
    assert [v.confidence for v in trace.verifications[1:]] == list(map(float, scores))
    assert len(trace.steps) == 2 and trace.budget["spent_tokens"] == 80
    assert trace.extensions["openclaw"]["verification_tokens"] == 40
    assert json.loads(calls[2][2]["messages"][-1]["content"])["outputs"]["edit"] == "edited"


def test_invalid_judge_reply_fails_closed(gateway, tmp_path):
    _, replies = gateway
    replies.extend((200, completion(text)) for text in ("draft", "edited", "probably 99%"))
    loop = parse_file(EXAMPLE)
    loop.verify.semantic = ["judge:correctness>=90"]
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert trace.outcome == "error"
    assert trace.verifications[-1].status == "fail"
    assert trace.verifications[-1].confidence is None
    assert trace.budget["spent_tokens"] == 60


def test_default_is_offline_without_telemetry(gateway, tmp_path, monkeypatch):
    calls, _ = gateway
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("infini.cli.emit_run_telemetry", lambda *args: pytest.fail("unexpected telemetry"))
    result = CliRunner().invoke(cli, ["run", str(EXAMPLE), "-e", "openclaw", "-o", str(tmp_path)])
    assert result.exit_code == 0, result.output
    trace = json.loads((tmp_path / "run.json").read_text())
    assert trace["outcome"] == "verified"
    assert trace["extensions"]["openclaw"]["mode"] == "mock"
    assert not calls


@pytest.mark.parametrize("stop", ["cost>=0.0001", "dollars>=0.0001", "tokens>=20", "budget_remaining<50%"])
def test_stricter_stop_before_dependent_step(gateway, tmp_path, stop):
    calls, replies = gateway
    replies.append((200, completion()))
    loop = parse_file(EXAMPLE)
    loop.budget.tokens = 40
    loop.stop_when.append(stop)
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert trace.outcome == "budget_exceeded" and len(calls) == 1
    assert trace.budget["spent_tokens"] == 20
    if stop.startswith("budget_remaining"):
        assert calls[0][2]["max_completion_tokens"] == 20


def test_expired_deadline_records_partial_trace(monkeypatch, tmp_path):
    now = 100.0

    def delayed_reply(port, prompt, timeout, tokens):
        nonlocal now
        assert 0 < timeout <= 6.0
        now += 7
        return "partial", 7, 3

    monkeypatch.setenv("INFINI_OPENCLAW_PORT", "18789")
    monkeypatch.setattr(openclaw, "monotonic", lambda: now)
    monkeypatch.setattr(openclaw, "_complete", delayed_reply)
    loop = parse_file(EXAMPLE)
    loop.budget.minutes = 0.1
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert trace.outcome == "budget_exceeded" and len(trace.steps) == 1
    assert trace.budget["spent_minutes"] == 0.12
    assert json.loads((tmp_path / "run.json").read_text())["outcome"] == "budget_exceeded"


def test_judging_cannot_exceed_dispatch_limit(gateway, tmp_path):
    calls, replies = gateway
    replies.extend((200, completion(reply)) for reply in ("first", "second", "94"))
    loop = parse_file(EXAMPLE)
    loop.budget.tokens = 60
    loop.verify.semantic = ["judge:correctness>=90", "rubric:readability>=80"]
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert len(calls) == 3
    assert trace.outcome == "budget_exceeded" and trace.budget["spent_tokens"] == 60
    assert trace.extensions["openclaw"]["verification_tokens"] == 20


def test_confidence_stop_keeps_failed_checks_unverified(gateway, tmp_path):
    calls, replies = gateway
    replies.extend((200, completion(reply)) for reply in ("first", "second", "86"))
    loop = parse_file(EXAMPLE)
    loop.stop_when = ["iterations>=5", "confidence>=85"]
    loop.verify.semantic = ["judge:correctness>=90"]
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert trace.outcome == "unverified" and trace.iterations == 1
    assert trace.verifications[-1].status == "fail" and len(calls) == 3


@pytest.mark.parametrize("bad", ["shell", "wallet", "unknown", "bad-limit", "bad-check", "duplicate-role"])
def test_unsupported_requests_rejected_before_spending(gateway, tmp_path, bad):
    calls, _ = gateway
    loop = parse_file(EXAMPLE)
    if bad == "shell":
        loop.verify.syntactic = ["echo no:exit_zero"]
    elif bad == "wallet":
        loop.budget.payment_method = "wallet"
    elif bad == "unknown":
        loop.stop_when = ["predicate:custom"]
    elif bad == "bad-limit":
        loop.stop_when.append("budget_remaining<101%")
    elif bad == "bad-check":
        loop.verify.semantic = ["judge:answer>=101"]
    elif bad == "duplicate-role":
        loop.agents.append(loop.agents[0])
    trace = openclaw.run(loop, tmp_path, mock=False, working_dir=tmp_path)
    assert trace.outcome == "error" and not calls


def test_out_of_order_graph_includes_only_direct_dependencies(gateway, tmp_path):
    from dataclasses import replace

    calls, replies = gateway
    replies.extend((200, completion(text)) for text in ("reply one", "reply two", "edited text"))
    loop = parse_file(EXAMPLE)
    draft, edit = loop.steps
    loop.steps = [edit, replace(draft, id="other", name="other"), draft]
    trace = openclaw.run(loop, tmp_path, mock=False)
    assert trace.outcome == "verified"
    assert {s.id for s in trace.steps[:2]} == {"other", "draft"}
    assert trace.steps[2].id == "edit"
    draft_text = next(s.extensions["openclaw"]["content"] for s in trace.steps if s.id == "draft")
    assert [json.loads(c[2]["messages"][-1]["content"])["dependencies"] for c in calls] == [
        {}, {}, {"draft": draft_text},
    ]
