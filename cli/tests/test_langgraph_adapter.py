"""Test the LangGraph adapter against the conformance suite."""
import pytest
import sys
from pathlib import Path

# Add the adapters directory to path
# test file is at cli/tests/test_langgraph_adapter.py
# adapter is at adapters/langgraph/langgraph_adapter.py
# need to go up 3 levels from cli/tests/ to repo root
repo_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(repo_root / "adapters" / "langgraph"))

from langgraph_adapter import LangGraphAdapter
from infini.parse import parse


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


# --- replay from a selected step -------------------------------------------

import json

from infini.replay import replay as infini_replay


def _source_run(tmp_path):
    adapter = LangGraphAdapter()
    source = tmp_path / "source"
    run = adapter.run(adapter.parse(VALID_LOOPFILE), mock=True, output_dir=source, verbose=False)
    return adapter, source, run


@pytest.mark.parametrize("frozen", [False, True])
def test_langgraph_replay_preserves_identity(tmp_path, frozen):
    _, source, run = _source_run(tmp_path)
    before = (source / "run.json").read_bytes()
    result = infini_replay(source, from_step="s2", freeze_model_calls=frozen,
                           output_dir=tmp_path / "out", verbose=False)
    assert result.engine["type"] == "langgraph"
    assert result.loopfile_hash == run.loopfile_hash
    assert result.loopfile == run.loopfile
    assert result.replay_from_step == "s2"
    assert result.replay_of
    assert [s.id for s in result.steps] == ["s1", "s2"]
    assert result.verifications
    assert result.extensions["replay"]["frozen"] is frozen
    assert (source / "run.json").read_bytes() == before
    saved = json.loads((tmp_path / "out" / "run.json").read_text())
    assert saved["loopfile_hash"] == run.loopfile_hash


def test_langgraph_replay_executes_only_remaining_nodes(tmp_path, monkeypatch):
    _, source, run = _source_run(tmp_path)
    calls = []
    orig = LangGraphAdapter._mock_execute_node

    def counting(self, node_def, name, iteration):
        calls.append(node_def["id"])
        return orig(self, node_def, name, iteration)

    monkeypatch.setattr(LangGraphAdapter, "_mock_execute_node", counting)
    result = infini_replay(source, from_step="s2", output_dir=tmp_path / "n", verbose=False)
    assert calls == ["s2"]
    assert result.steps[0].cost == run.steps[0].cost


def test_langgraph_frozen_replay_executes_nothing(tmp_path, monkeypatch):
    _, source, run = _source_run(tmp_path)

    def boom(*a, **k):
        raise AssertionError("must not execute")

    monkeypatch.setattr(LangGraphAdapter, "_mock_execute_node", boom)
    monkeypatch.setattr("infini.replay.mock_execute", boom)
    result = infini_replay(source, from_step="s2", freeze_model_calls=True,
                           output_dir=tmp_path / "f", verbose=False)
    assert result.steps[1].cost == run.steps[1].cost
    assert result.outcome == run.outcome
    assert [v.check for v in result.verifications] == [v.check for v in run.verifications]


def test_langgraph_replay_missing_step_reports(tmp_path, capsys):
    _, source, _ = _source_run(tmp_path)
    out = tmp_path / "missing"
    assert infini_replay(source, from_step="s99", output_dir=out, verbose=False) == {}
    assert not out.exists()
    assert "s99" in capsys.readouterr().out


def test_langgraph_replay_reports_missing_state(tmp_path):
    from langgraph_adapter import ReplayStateError

    adapter, source, _ = _source_run(tmp_path)
    data = json.loads((source / "run.json").read_text())
    del data["steps"][1]["action"]
    with pytest.raises(ReplayStateError, match="missing 'action'"):
        adapter.replay(data, "s2")
    data["steps"] = []
    with pytest.raises(ReplayStateError, match="no recorded steps"):
        adapter.replay(data, "s1")


def test_reference_replay_unchanged(tmp_path):
    src = tmp_path / "ref"
    src.mkdir()
    step = {"id": "s1", "name": "a", "status": "ok", "action": "x",
            "agent": "builder", "artifacts": [], "cost": {}}
    (src / "run.json").write_text(json.dumps({
        "loopfile": "infini/ref@1.0.0", "loopfile_hash": "sha256:x",
        "engine": {"type": "infini-reference", "version": "1.0.0"},
        "steps": [step], "verifications": [], "outcome": "verified",
    }))
    result = infini_replay(src, from_step="s1", output_dir=tmp_path / "o", verbose=False)
    assert result.engine["type"] == "infini-reference-replay"
