# INFINI × AutoGen Adapter

> **Status: Preview (mock only).** Parse and mock Run are implemented.
> Live execution on AutoGen is **not** implemented and fails closed.
> Verify, Inspect, Replay and Diff are not claimed.

AutoGen (https://github.com/microsoft/autogen) is Microsoft's multi-agent
conversation framework. This adapter maps each Loopfile `AGENTS` entry to an
AutoGen agent and each `STEPS` entry to one turn of the conversation.

## Usage

```bash
infini run adapters/autogen/examples/research-loop.yaml --engine autogen --mock
```

```python
from autogen_adapter import AutoGenAdapter
trace = AutoGenAdapter().run(loopfile, mock=True)
```

Mock mode needs no `autogen` install and produces deterministic costs.
`--live` raises `RuntimeError` if `autogen` is missing and
`NotImplementedError` otherwise.

## Conformance

| Capability | Status |
| --- | :---: |
| Parse Loopfile | ✅ |
| Run Loop (mock) | ✅ |
| Run Loop (live) | ❌ |
| Verify / Inspect / Replay / Diff | ❌ |

Tests: `cli/tests/test_autogen_adapter.py`.

License: MIT. AutoGen is © Microsoft Corporation, also MIT licensed.
