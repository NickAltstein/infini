# Claude Agent SDK text artifacts

A station display and a spoken announcement need different copy. If an agent
returns only the display line, a successful model turn can still leave the
announcement missing. This adapter maps a step's `produces` list to a closed
JSON schema and checks the SDK result against it before a caller uses the text.

## Offline example

From the repository root, install `python -m pip install -e ./cli pytest`.
Parsing uses the INFINI parser and packaged v1 schema. To build SDK options
and try the result below, also install `python -m pip install claude-agent-sdk==0.2.200`.

```python
from pathlib import Path

from claude_agent_sdk import ResultMessage
from adapters.claude_agent import ADAPTER

adapter = ADAPTER()
path = Path("adapters/claude_agent/examples/Loopfile.yaml")
loop = adapter.parse(path.read_text(encoding="utf-8"))
request = adapter.request(loop, "inform")
options = request.options()
print(request.prompt, options.output_format)

# Stand in for a completed SDK turn. No credentials or network required.
message = ResultMessage(
    subtype="success",
    is_error=False,
    num_turns=1,
    session_id="example",
    duration_ms=0,
    duration_api_ms=0,
    structured_output={
        "display.txt": "Sunday before noon: use platform 4 instead of 2.",
        "announcement.txt": "Platform 2 is closed until noon on Sunday. "
        "Use platform 4, where the lift is working.",
    },
)
print(request.artifacts(message)["display.txt"])
```

## Boundaries

- **PARSE only** in the [adapter interface](../../sdk/adapter-interface.md).
  Schema errors retain INFINI's `ParseError.errors` field paths.
- `request` is an optional helper for a single independent text step.
  It requires one matching agent, a Claude tier (`haiku`, `sonnet` or `opus`)
  and distinct nonblank output names. Unresolved dependencies, commands,
  agent tools and top-level tools are rejected with `ValueError`.
- `artifacts` rejects failed or interrupted turns with `ValueError` and
  malformed payloads with `jsonschema.ValidationError`. Names are dictionary
  keys. No files are written. Content quality remains the caller's concern.
- No SDK session, CLI engine, retries, budget enforcement or verification
  loop is started. Review the input before sending any prompt to a provider.

## Tests

```sh
python -m pytest adapters/claude_agent -q
python -m infini validate adapters/claude_agent/examples/Loopfile.yaml
python -m infini certify adapters/claude_agent --mock
```

The tests call the adapter on both fixture suites. Two SDK-specific tests
skip if the optional package is absent. The CLI certifier currently uses the
reference runner for mock execution, so its result does not establish Claude
execution support.

Implemented against the INFINI minimal adapter template and the
[Claude Agent SDK for Python](https://github.com/anthropics/claude-agent-sdk-python).
MIT, as for other INFINI adapters.
