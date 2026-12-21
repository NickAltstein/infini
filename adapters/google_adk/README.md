# Google ADK adapter

Use this adapter to validate a Loopfile and build a local [Google ADK workflow](https://adk.dev/graphs/) from its step dependencies. The example checks a set of captions for overlaps and long lines in two independent branches. A final step combines their findings.

## Try the example

From the repository root, in a fresh virtual environment with Python 3.11 or newer, run the following commands.

```sh
python -m pip install -e ./cli google-adk==2.17.1 pytest
python -m adapters.google_adk.examples.captions
python -m pytest -q adapters/google_adk/tests
```

The sample reports an overlap at cue 2 and a line longer than 42 characters at cue 3.

```json
{"long_lines": [3], "overlaps": [2]}
```

The example runs in memory with local functions. It needs no API keys, network connection at runtime, or model calls. The parser also works without installing Google ADK.

## Parse a Loopfile

```python
from pathlib import Path
from adapters.google_adk import ADAPTER, ValidationError

adapter = ADAPTER()
try:
    loop = adapter.parse(Path("adapters/google_adk/examples/captions.yaml").read_text())
except ValidationError as error:
    print(error.errors)
    raise
print([step.id for step in loop.steps])
```

The parser uses INFINI's packaged v1 schema and returns its Loopfile dataclass. The raw mapping retains the order of the document. Each validation error contains a path and a message. An empty path identifies the document root.

## Bind local functions

Call `adapter.bind(loop, handlers)` to obtain a Google ADK `Workflow`. See [the runnable example](examples/captions.py) for the handler table and the in-memory runner.

- Register a trusted function for each `(uses, action)` pair. The adapter never imports code by action name. Supply the input data in root handlers. The runner's initial message just starts the workflow.
- Each function receives a dictionary mapping its immediate dependency IDs to their outputs. A root receives an empty dictionary. Synchronous and asynchronous handlers can return a JSON object or array. Treat inputs as read-only when steps share a predecessor.
- Independent branches can finish in either order. Each join waits for all parents and passes their results in the declared dependency order.
- With one terminal step the workflow returns that step's result. With several it returns a dictionary keyed by terminal step ID in declaration order.
- Binding rejects duplicate names or IDs, unresolved references, cycles, repeated dependencies, missing handlers and steps with retry policies. Bind trusted, local, side-effect-free functions.

## Capability and limits

Only `parse_loopfile` is declared. The optional builder translates the step graph for a single ADK pass. It does not implement INFINI's full run contract. The caller owns inputs, execution limits and interpretation of results. There is no tool launch, prompt execution, resource accounting, retry, verification, persistence, replay or trace export. The CLI's engine options are unchanged.

```sh
infini certify adapters/google_adk --engine infini --mock
```

That command reads the manifest and exercises INFINI's reference runner. The workflow tests above exercise Google ADK itself. They cover a join with forward references, independent terminal outputs and rejection of invalid bindings.

## Attribution

This adapter follows the [INFINI adapter interface](../../sdk/adapter-interface.md) and uses the public Google ADK Python API. The adapter, example, documentation and tests were created with OpenAI Codex and are contributed under the repository's MIT terms for adapters.
