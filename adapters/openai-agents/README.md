# OpenAI Agents SDK, local execution

Each step attempt runs through an SDK `Agent` and `Runner.run_sync`. An in-process
model receives the step arguments and returns a structured `MockResult`. The SDK
validates that response before INFINI records it. INFINI owns iteration,
retries, verification, cost limits and trace persistence.

## Run from a checkout

Use Python 3.11 or later. From the repository root, run the following commands.

```sh
python -m pip install -e '.[openai-agents]'
infini run adapters/openai-agents/packing/Loopfile.yaml --engine openai-agents --mock -o runs/packing-mock
infini inspect runs/packing-mock
infini conformance tests/conformance --engine openai-agents --mock
infini certify adapters/openai-agents --mock
```

The default step function is INFINI's deterministic simulator. The first
command after installation produces a trace with simulated costs and artifact
names. Look for `openai-agents` in `run.json` under `engine.type`. The manifest
selects the engine for certification. To export spans locally, add `--otel` to
the run command.

This adapter requires no API key. It disables SDK tracing and skips the CLI
telemetry call. It rejects `--live`. It does not stream, run hosted models,
launch MCP servers or provide adapter-specific replay or diff. As with other
engines, use trusted inputs for `--work-dir` because syntactic checks can run
commands. The SDK runner is synchronous. In an async application, call the
adapter from a worker thread.

## Reconcile a shipment

```sh
python adapters/openai-agents/packing/check.py runs/packing
```

This example uses a Python function supplied by the caller. The packer counts
the items scanned into two crates. The checker reads the first step's JSON,
compares the counts against an order, and saves a second file. A total-count
check would pass because both sides contain six items. The actual comparison
finds a missing mug and an extra cup.

```json
{"missing": {"mug": 1}, "surplus": {"cup": 1}}
```

Inspect `runs/packing/counts.json`, `exceptions.json` and `run.json`. The two
syntactic checks read the files. The verified outcome means the reconciliation
completed successfully. The order still needs correction.

## Supply a local handler

Import `OpenAIAgentsAdapter` from `infini.openai_agents` and pass an ordinary
Python callable as `handler`. It receives the keyword arguments of
`infini.mock.mock_execute` including `step_id`, `action`, `agent_role`,
`produces`, `iteration` and `retry_attempt`. Return a `MockResult` with the
artifacts, measured or simulated costs, token counts and status. Only trusted
application code supplies the callable. YAML cannot import a handler. Use
`inspect(directory)` to load the typed trace. An expected public key can be
provided to require a matching signed result.

The implementation uses the [OpenAI Agents SDK for Python](https://developers.openai.com/api/docs/guides/agents/quickstart?lang=python)
and INFINI's reference loop. Tested with `openai-agents==0.28.0`. The
contribution follows the repository's MIT license.
