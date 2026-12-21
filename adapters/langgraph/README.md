# INFINI × LangGraph Adapter

> **The proof of portability.** The same Loopfile runs on both the INFINI reference engine and LangGraph, producing equivalent traces.

## Status: Preview

- ✅ `parse_loopfile` — parses any v1.0 Loopfile
- ✅ `run_loop` — executes in mock mode (deterministic, no API key)
- ✅ `verify` — runs syntactic + semantic checks
- ✅ `inspect_trace` — produces INFINI-format `run.json`
- ✅ `replay` — resume mock runs, opt into live replay or freeze recorded steps
- 🚧 `diff` — planned
- 🚧 Live mode (requires `langgraph` installed) — planned

## Install

```bash
pip install infini-cli[langgraph]
```

## Use

```bash
# Run a Loopfile on LangGraph (mock mode)
infini run loop.yaml --engine langgraph --mock

# Compare traces between engines
infini run loop.yaml --mock -o runs/reference/
infini run loop.yaml --engine langgraph --mock -o runs/langgraph/
infini diff runs/reference/run.json runs/langgraph/run.json
```

## Replay a saved run

From the repository root with the CLI installed in editable mode:

```bash
infini run adapters/langgraph/examples/replay.yaml --engine langgraph --mock -o runs/draft
infini replay runs/draft --step s2 -o runs/review
infini replay runs/review --freeze-model-calls -o runs/frozen
```

The adapter keeps the completed prefix and its budget, then re-executes
the named step and subsequent nodes using the same mock engine. It runs
verification again. The new trace records the original path and start step.
Use a fresh destination outside the source directory. Omitting the destination
creates a unique sibling directory.

In Python, try `LangGraphAdapter().replay("runs/draft", "s2", {"action": "revise"})`.
The named step accepts changes to `action`, `name`, `uses` and `produces`.
The checkpoint includes the objective, steps and verification rules.
Treat the trace as private if those contain sensitive information.

For a trusted live checkpoint, `infini replay runs/live --step s2 --live`
calls the configured provider for the suffix and verification. This can cost
money. Review the saved inputs first. The Python equivalent is `live=True`.
Live calls are disabled by default. Repeated IDs select the first occurrence.

For older traces or offline playback of live runs use `--freeze-model-calls`. It copies recorded
step results and checks without calling a model. It cannot apply mutations,
recover unrecorded text or restore external files.

## How it works

```text
Loopfile (YAML)
  ↓
LangGraphAdapter.parse()
  ↓
LangGraphAdapter.to_state_graph()
  ├─ STEPS → LangGraph nodes
  ├─ depends_on → LangGraph edges
  ├─ VERIFY → conditional edges (pass → exit, fail → retry)
  └─ BUDGET → recursion limit + cost tracking
  ↓
LangGraphAdapter.run()
  ↓
INFINI Trace (run.json — same format as reference engine)
```

## Architecture

The adapter translates Loopfile primitives to LangGraph primitives:

| Loopfile | LangGraph |
|----------|-----------|
| `STEPS` | Nodes in a `StateGraph` |
| `depends_on` | Edges between nodes |
| `VERIFY` | Conditional edge after last node |
| `BUDGET` | Recursion limit + cost tracking |
| `STOP_WHEN` | Graph termination conditions |
| `AGENTS` | Node functions with model tier resolution |

## Tests

```bash
python -m pytest cli/tests/test_langgraph_adapter.py -q
```

5 tests covering: parsing, graph translation, mock execution, trace format compatibility, and budget enforcement.

## Attribution

Pattern adapted from LangGraph's StateGraph architecture.
