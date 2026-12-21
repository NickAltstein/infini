"""Exercise the installed CLI boundary against a local Hermes protocol fixture."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest
import yaml
from click.testing import CliRunner
from infini.cli import cli
from infini.parse import parse_file

EXAMPLE = (
    Path(__file__).resolve().parents[2] / "adapters/hermes/examples/local-triage.yaml"
)


def completion(text="A", sent=10, received=2):
    return {
        "choices": [
            {"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": sent, "completion_tokens": received},
    }


@pytest.fixture
def gateway(monkeypatch, tmp_path):
    calls, replies = [], []
    key = "hermes-test-only"

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            assert self.headers["Authorization"] == f"Bearer {key}"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert body["model"] == "hermes-agent" and not body["stream"]
            assert len(body["messages"]) == 1 and body["messages"][0]["role"] == "user"
            calls.append(json.loads(body["messages"][0]["content"]))
            response = (
                replies.pop(0) if replies else (500, {"unexpected": "extra call"})
            )
            if callable(response):
                response = response()
            status, data = response if isinstance(response, tuple) else (200, response)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def log_message(self, *args):
            pass

    monkeypatch.setenv("INFINI_HERMES_KEY", key)
    monkeypatch.setenv("INFINI_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.chdir(tmp_path)
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setenv("INFINI_HERMES_PORT", str(server.server_port))
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            yield calls, replies
        finally:
            server.shutdown()
            thread.join()


def invoke(*args, code=0):
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == code, (result.output, result.exception)
    assert "hermes-test-only" not in result.output
    return result.output


def trace(path="out/run.json"):
    contents = Path(path).read_text()
    assert "hermes-test-only" not in contents
    result = json.loads(contents)
    assert result["engine"]["type"] == "hermes"
    return result


def run_live(raw=None, *args, code=0):
    path = EXAMPLE
    if raw:
        path = Path("example.yaml")
        path.write_text(yaml.safe_dump(raw))
    invoke(
        "run", str(path), "--engine", "hermes", "--live", "-o", "out", *args, code=code
    )
    return trace()


def test_dependency_order_and_semantic_budget(gateway):
    calls, replies = gateway
    loop = parse_file(EXAMPLE).raw
    loop["STEPS"].insert(
        0,
        {
            "id": "publish",
            "name": "Label",
            "uses": "editor",
            "action": "label",
            "depends_on": ["classify"],
        },
    )
    loop["VERIFY"]["semantic"] = ["judge:correctness>=80"]
    replies.extend(
        [
            completion(),
            completion("documentation"),
            completion('{"passed": true, "confidence": 93}'),
        ]
    )
    result = run_live(loop)
    assert result["outcome"] == "verified"
    assert result["extensions"]["hermes"]["mode"] == "live"
    assert result["budget"]["spent_tokens"] == 36
    assert result["budget"]["spent_dollars"] == pytest.approx(0.00018)
    assert [s["id"] for s in result["steps"]] == ["classify", "publish"]
    assert calls[0]["objective"] == loop["OBJECTIVE"]
    assert calls[1]["inputs"] == {"classify": "A"}
    assert calls[2]["answers"]["publish"] == "documentation"
    assert result["verifications"][-1]["confidence"] == 93


def test_mock_is_offline_and_explicit(gateway, monkeypatch):
    calls, _ = gateway
    monkeypatch.delenv("INFINI_HERMES_KEY")
    invoke("run", str(EXAMPLE), "--engine", "hermes", "-o", "out")
    assert trace()["extensions"]["hermes"]["mode"] == "reference-mock"
    assert run_live(code=1)["outcome"] == "error"
    invoke("run", str(EXAMPLE), "--engine", "hermes", "--plan", code=2)
    assert not calls


@pytest.mark.parametrize(
    "reply",
    [
        (401, {"message": "hermes-test-only"}),
        (503, {"message": "backend down"}),
        (302, {}),
        {},
        completion("  "),
        completion(sent=-1),
        {**completion(), "hermes": {"partial": True}},
        {**completion(), "hermes": {"completed": False}},
        {**completion(), "hermes": {"failed": True}},
        {
            "choices": [
                {"message": {"content": "truncated"}, "finish_reason": "length"}
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 3},
        },
    ],
)
def test_bad_gateway_response_stops_dependent_work(gateway, reply):
    calls, replies = gateway
    loop = parse_file(EXAMPLE).raw
    loop["STEPS"].append(
        {
            "id": "second",
            "name": "next",
            "uses": "editor",
            "action": "read",
            "depends_on": ["classify"],
        }
    )
    replies.append(reply)
    result = run_live(loop, code=1)
    assert result["outcome"] == "error"
    assert result["steps"][0]["status"] == "failed"
    assert not result["verifications"]
    assert len(calls) == 1


@pytest.mark.parametrize(
    "cap,brake",
    [
        ("tokens>=12", "max_tokens"),
        ("cost>=0.00005", "max_dollars"),
    ],
)
def test_limit_stops_before_judge(gateway, cap, brake):
    calls, replies = gateway
    replies.append(completion())
    loop = parse_file(EXAMPLE).raw
    loop["STOP_WHEN"].append(cap)
    loop["VERIFY"]["semantic"] = ["judge:correctness>=80"]
    result = run_live(loop, code=1)
    assert len(calls) == 1
    assert result["outcome"] == "budget_exceeded"
    assert result["extensions"]["loop_brakes"]["tripped"]["brake"] == brake


@pytest.mark.parametrize(
    "reply,outcome",
    [
        ("not a score", "error"),
        ('{"passed": true, "confidence": 150}', "error"),
        ('{"passed": true, "confidence": 12}', "unverified"),
        ('{"passed": false, "confidence": 95}', "unverified"),
    ],
)
def test_judge_cannot_silently_pass(gateway, reply, outcome):
    _, replies = gateway
    replies.extend([completion(), completion(reply)])
    loop = parse_file(EXAMPLE).raw
    loop["VERIFY"]["semantic"] = ["judge:correctness>=80"]
    assert run_live(loop, code=1)["outcome"] == outcome


def test_artifacts_and_syntax_need_real_evidence(gateway, tmp_path):
    calls, replies = gateway
    loop = parse_file(EXAMPLE).raw
    loop["STEPS"][0]["produces"] = ["queue.txt"]
    loop["VERIFY"]["syntactic"] = [
        "queue.txt:exists",
        "queue.txt:contains:documentation",
    ]
    assert run_live(loop, code=1)["outcome"] == "error"
    assert not calls
    replies.append(completion("wrote the file"))
    missing = run_live(loop, "--work-dir", str(tmp_path), code=1)
    assert missing["steps"][0]["artifacts"] == []
    assert missing["steps"][0]["status"] == "failed"

    (tmp_path / "queue.txt").write_text("previous report")
    replies.append(completion("wrote the file"))
    stale = run_live(loop, "--work-dir", str(tmp_path), code=1)
    assert stale["outcome"] == "error"

    def produce():
        (tmp_path / "queue.txt").write_text("documentation")
        return completion()

    replies.append(produce)
    real = run_live(loop, "--work-dir", str(tmp_path))
    assert real["steps"][0]["artifacts"] == ["queue.txt"]
    assert real["outcome"] == "verified"


@pytest.mark.parametrize("dependency", ["missing", "classify"])
def test_bad_graph_never_contacts_gateway(gateway, dependency):
    calls, _ = gateway
    loop = parse_file(EXAMPLE).raw
    loop["STEPS"][0]["depends_on"] = [dependency]
    assert run_live(loop, code=1)["outcome"] == "error"
    assert not calls


def test_conformance_and_certify_reach_hermes(gateway, tmp_path):
    calls, replies = gateway
    suite = tmp_path / "suite"
    case = suite / "example"
    case.mkdir(parents=True)
    (case / "Loopfile.yaml").write_bytes(EXAMPLE.read_bytes())
    replies.extend([completion(), completion()])
    invoke("conformance", str(suite), "--engine", "hermes", "--live")
    assert trace("runs/conformance/example/run.json")["outcome"] == "verified"
    invoke(
        "certify",
        str(EXAMPLE.parents[1]),
        "--engine",
        "hermes",
        "--conformance-dir",
        str(suite),
        "--live",
        "-o",
        "report",
    )
    assert trace("runs/certify/hermes/example/run.json")["outcome"] == "verified"
    assert len(calls) == 2


def test_no_inference_after_minute_limit(gateway, monkeypatch):
    from types import SimpleNamespace

    from infini import hermes

    calls, replies = gateway
    now = [0.0]
    monkeypatch.setattr(hermes, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def slow_reply():
        now[0] += 121
        return completion()

    replies.append(slow_reply)
    result = run_live(code=1)
    assert result["outcome"] == "budget_exceeded" and len(calls) == 1
    assert result["extensions"]["loop_brakes"]["tripped"]["brake"] == "max_minutes"


def test_token_cap_includes_judging(gateway):
    calls, replies = gateway
    loop = parse_file(EXAMPLE).raw
    loop["BUDGET"]["tokens"] = 24
    loop["VERIFY"]["semantic"] = ["judge:correctness>=80", "judge:clarity>=80"]
    replies.extend([completion(), completion('{"passed": true, "confidence": 95}')])
    result = run_live(loop, code=1)
    assert result["outcome"] == "budget_exceeded" and len(calls) == 2
    assert result["budget"]["spent_tokens"] == 24
