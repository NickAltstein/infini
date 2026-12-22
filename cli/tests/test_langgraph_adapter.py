"""Test the LangGraph adapter against the conformance suite."""
import sys
from pathlib import Path

import pytest

# Add the adapters directory to path
# test file is at cli/tests/test_langgraph_adapter.py
# adapter is at adapters/langgraph/langgraph_adapter.py
# need to go up 3 levels from cli/tests/ to repo root
repo_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(repo_root / "adapters" / "langgraph"))

from infini.parse import parse
from langgraph_adapter import LangGraphAdapter

VALID_LOOPFILE = """\
LOOPFILE: "1.0"
name: test-langgraph
version: 1.0.0
OBJECTIVE: "Test the LangGraph adapter."
AGENTS:
  - { name: builder, role: builder, model_tier: sonnet }
  - { name: verifier, role: verifier, model_tier: haiku }
STEPS:
  - { id: s1, name: step1, action: do_thing, uses: builder, produces: [out.txt] }
  - { id: s2, name: step2, action: verify, uses: verifier, depends_on: [s1] }
VERIFY:
  syntactic: ["out.txt:exists"]
  semantic: ["judge:quality>=80"]
  confidence_threshold: 80
BUDGET: { dollars: 5, minutes: 10 }
STOP_WHEN: ["all_verify_passed"]
"""


def test_langgraph_adapter_parses_loopfile():
    """The adapter can parse a Loopfile."""
    adapter = LangGraphAdapter()
    lf = adapter.parse(VALID_LOOPFILE)
    assert lf.name == "test-langgraph"
    assert len(lf.steps) == 2


def test_langgraph_adapter_translates_to_state_graph():
    """The adapter translates steps to nodes and depends_on to edges."""
    adapter = LangGraphAdapter()
    lf = adapter.parse(VALID_LOOPFILE)
    graph = adapter.to_state_graph(lf)

    assert "s1" in graph["nodes"]
    assert "s2" in graph["nodes"]
    assert graph["entry"] == "s1"
    assert len(graph["edges"]) >= 2  # s1→s2 + s2→verify

    # Check edge from s1 to s2 (depends_on)
    dep_edges = [e for e in graph["edges"] if e["from"] == "s1" and e["to"] == "s2"]
    assert len(dep_edges) == 1


def test_langgraph_adapter_run_mock_produces_trace():
    """Running in mock mode produces a valid INFINI trace."""
    adapter = LangGraphAdapter()
    lf = adapter.parse(VALID_LOOPFILE)
    trace = adapter.run(lf, mock=True, output_dir="/tmp/test-lg-run", verbose=False)

    assert trace.outcome == "verified"
    assert trace.engine["type"] == "langgraph"
    assert len(trace.steps) == 2  # s1 + s2
    assert trace.steps[0].id == "s1"
    assert trace.steps[1].id == "s2"
    assert len(trace.verifications) == 2  # 1 syntactic + 1 semantic


def test_langgraph_trace_format_matches_reference():
    """The LangGraph trace has the same structure as the reference engine trace."""
    adapter = LangGraphAdapter()
    lf = adapter.parse(VALID_LOOPFILE)
    trace = adapter.run(lf, mock=True, output_dir="/tmp/test-lg-format", verbose=False)

    # Check trace has all required fields (same as reference engine)
    assert trace.loopfile is not None
    assert trace.loopfile_hash is not None
    assert trace.engine is not None
    assert trace.started_at is not None
    assert trace.ended_at is not None
    assert trace.iterations >= 1
    assert isinstance(trace.steps, list)
    assert isinstance(trace.verifications, list)
    assert isinstance(trace.budget, dict)
    assert "spent_dollars" in trace.budget
    assert "spent_minutes" in trace.budget


def test_langgraph_adapter_budget_enforcement():
    """The adapter enforces BUDGET."""
    adapter = LangGraphAdapter()
    lf = adapter.parse(VALID_LOOPFILE.replace("dollars: 5", "dollars: 0.001"))
    trace = adapter.run(lf, mock=True, output_dir="/tmp/test-lg-budget", verbose=False)
    assert trace.outcome == "budget_exceeded"


def test_resume_only_executes_suffix(tmp_path, monkeypatch):
    adapter = LangGraphAdapter()
    source = tmp_path / "source"
    original = adapter.run(parse(VALID_LOOPFILE), output_dir=source, verbose=False)
    before = (source / "run.json").read_bytes()
    calls = []
    execute = adapter._mock_execute_node

    def record(node, name, iteration):
        calls.append(node["id"])
        return execute(node, name, iteration)

    monkeypatch.setattr(adapter, "_mock_execute_node", record)
    dest = tmp_path / "replay"
    result = adapter.replay(source, "s2", {"action": "review"}, output_dir=dest)
    assert calls == ["s2"]
    assert result.steps[0] == original.steps[0]
    assert result.steps[1].action == "review"
    assert result.budget == original.budget
    assert result.loopfile_hash != original.loopfile_hash
    assert result.replay_from_step == "s2"
    assert result.replay_of == str(source / "run.json")
    assert before == (source / "run.json").read_bytes()
    assert adapter.replay(dest, "s2").steps[1].action == "review"


@pytest.mark.parametrize("fixture", sorted((repo_root / "tests/conformance").glob("*/Loopfile.yaml")),
                         ids=lambda path: path.parent.name)
def test_langgraph_replay_conformance(fixture, tmp_path):
    import json

    from infini.replay import replay
    from infini.trace import load_trace

    run = tmp_path / "run"
    src = LangGraphAdapter().run(parse(fixture.read_text()), output_dir=run, verbose=False)
    expected = json.loads(fixture.with_name("expected.json").read_text())
    assert src.outcome == expected.get("expected_outcome", "verified")
    assert len(src.steps) == expected["expected_steps"]
    assert src.iterations <= expected.get("max_iterations", 5)
    for step in src.steps:
        dest = tmp_path / step.id
        result = replay(run / "run.json", from_step=step.id, output_dir=dest, verbose=False)
        assert result.engine["type"] == "langgraph"
        assert result.outcome == src.outcome
        assert result.budget == src.budget
        assert result.verifications == src.verifications
        assert [s.id for s in result.steps] == [s.id for s in src.steps]
        assert load_trace(dest / "run.json") == result.to_dict()


def test_replay_guards_and_frozen_calls(tmp_path, monkeypatch):
    adapter = LangGraphAdapter()
    run = tmp_path / "run"
    src = adapter.run(parse(VALID_LOOPFILE), output_dir=run, verbose=False)
    with pytest.raises(ValueError, match="step"):
        adapter.replay(run, "missing")
    with pytest.raises(ValueError, match="mutation"):
        adapter.replay(run, "s1", {"id": "new"})
    with pytest.raises(ValueError, match="output"):
        adapter.replay(run, "s1", output_dir=run)
    monkeypatch.setattr(adapter, "_mock_execute_node", lambda *_: pytest.fail("executed"))
    frozen = adapter.replay(run, "s2", freeze_model_calls=True)
    assert frozen.steps == src.steps
    assert frozen.budget == src.budget


def test_legacy_trace_requires_frozen_playback(tmp_path):
    from infini.trace import save_trace

    adapter = LangGraphAdapter()
    source = tmp_path / "legacy"
    trace = adapter.run(parse(VALID_LOOPFILE), output_dir=source, verbose=False)
    trace.extensions.clear()
    save_trace(trace, source / "run.json")
    with pytest.raises(ValueError, match="freeze-model-calls"):
        adapter.replay(source, output_dir=tmp_path / "resume")
    assert adapter.replay(source, freeze_model_calls=True).steps == trace.steps


def test_replay_retains_budget_cutoff(tmp_path):
    adapter = LangGraphAdapter()
    source = tmp_path / "original"
    lf = parse(VALID_LOOPFILE.replace("dollars: 5", "dollars: 0.001"))
    trace = adapter.run(lf, output_dir=source, verbose=False)
    replayed = adapter.replay(source)
    assert replayed.outcome == "budget_exceeded"
    assert replayed.budget == trace.budget
    assert len(replayed.steps) == 1


def test_live_replay_requires_explicit_consent_and_skips_prefix(tmp_path, monkeypatch):
    from click.testing import CliRunner
    from infini.cli import cli

    prompts = []

    def provider(client, messages, tools, tier):
        prompts.append(messages[0]["content"])
        return {"content": "95", "tokens_in": 12, "tokens_out": 9}

    monkeypatch.setattr(LangGraphAdapter, "_check_langgraph", lambda self: True)
    monkeypatch.setattr(LangGraphAdapter, "_get_llm_provider", lambda self: (provider, None))
    source = tmp_path / "live"
    adapter = LangGraphAdapter()
    original = adapter.run(parse(VALID_LOOPFILE), mock=False, output_dir=source, verbose=False)
    prompts.clear()
    runner = CliRunner()
    args = ["replay", str(source), "--step", "s2", "-o", str(tmp_path / "out")]
    blocked = runner.invoke(cli, args)
    assert blocked.exit_code != 0 and "--live" in blocked.output
    assert not prompts
    assert adapter.replay(source, "s2", freeze_model_calls=True).steps == original.steps
    assert not prompts
    resumed = runner.invoke(cli, [*args, "--live"])
    assert resumed.exit_code == 0, resumed.output
    assert len(prompts) == 2
    assert "step2" in prompts[0] and "confidence" in prompts[1]
    assert adapter.replay(tmp_path / "out", freeze_model_calls=True).budget == original.budget
