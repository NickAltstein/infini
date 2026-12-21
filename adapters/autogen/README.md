# Microsoft AutoGen Core adapter

Use this adapter to check a Loopfile's agent assignments, dependency order, retries and stopping rules before spending money on model calls. Install it from the repository root in a Python 3.11+ virtual environment.

```sh
python -m pip install -e '.[dev,autogen]'
infini validate adapters/autogen/examples/release-loop.yaml
infini run adapters/autogen/examples/release-loop.yaml --engine autogen --mock --otel -o runs/release
infini inspect runs/release
```

The example sends `draft` to the editor and `review` to the reviewer. The saved `run.json` should identify the engine as `autogen` and contain the two steps in that order. `--otel` adds an OpenTelemetry export.

## Execution model

Each run starts one in-process [Microsoft AutoGen Core](https://github.com/microsoft/autogen) runtime. Each `uses` name maps to a worker key. The adapter validates references and orders the graph before sending the first request. Steps execute sequentially. Retries return to the same worker. A run closes the runtime on exit, including when a budget stops execution.

INFINI supplies the parser, mock step results, budget checks, verification and trace writer. The CLI also stores step summaries in local SQLite. Artifact names, costs and model responses are simulated. The example does not create release notes. As with the reference engine, `--work-dir` enables real filesystem and command checks, so use it only with trusted Loopfiles. Both `--live` and `--plan` are rejected. There is no AutoGen-specific replay, parallel scheduling or MCP server execution.

## Verification

```sh
python -m pytest cli/tests/test_autogen_adapter.py -q
infini conformance tests/conformance --engine autogen --mock
infini certify adapters/autogen --mock
```

The tests observe messages sent through AutoGen Core and check the engine recorded in each saved trace. The conformance pass rate counts test cases. The compatibility percentage also accounts for capabilities declared in the manifest. A passing mock case does not establish support for live execution.
