# INFINI and OpenClaw

Run a text Loopfile against a local [OpenClaw Gateway](https://docs.openclaw.ai/gateway/openai-http-api). The runner ships in `infini-cli` and uses Python's standard HTTP client. A separate SDK installation is unnecessary.

## Try the example offline

From the repository root, install the CLI and run the two-step release note example.

```sh
python -m pip install -e ./cli
infini validate adapters/openclaw/examples/gateway-loop.yaml
infini run adapters/openclaw/examples/gateway-loop.yaml --engine openclaw --mock -o runs/openclaw-mock
infini conformance tests/conformance/ --engine openclaw --mock
```

Mock mode is the default. It uses the reference simulation and marks `extensions.openclaw.mode` as `mock`. The [compatibility matrix](../../spec/compatibility.md) reflects offline certification. A mock result provides no evidence of live Gateway availability.

## Run against a local Gateway

1. Configure a dedicated Gateway on loopback. Enable `gateway.http.endpoints.chatCompletions.enabled`, select a model and disable agent tools and outbound delivery. OpenClaw runs the configured agent with its own permissions. Client-side `tool_choice: "none"` alone cannot constrain the agent's built-in capabilities. For a dedicated text-only Gateway on OpenClaw 2026.12.16, use `"tools": {"deny": ["*"], "toolSearch": false}`. Disabling [tool search](https://docs.openclaw.ai/tools/tool-search) removes its three discovery controls. The deny rule restricts access.
2. Set `INFINI_OPENCLAW_PORT` to that Gateway's port. If the Gateway uses token authentication, supply its token in `OPENCLAW_GATEWAY_TOKEN` through the environment. Keep it out of the Loopfile.
3. Opt in with `--live`. Model calls can incur costs. Use a trusted local model for a no-charge smoke test.

```sh
INFINI_OPENCLAW_PORT=18789 infini run adapters/openclaw/examples/gateway-loop.yaml \
  --engine openclaw --live -o runs/openclaw-live
infini inspect runs/openclaw-live
```

Each step sends a non-streaming `POST /v1/chat/completions` to `127.0.0.1` using the Gateway's `openclaw/default` agent. A fresh session receives the objective, step, agent role, requested outputs and text from declared dependencies. The example's editor receives the writer's draft. The Gateway controls provider and model selection.

Inspect `steps[].extensions.openclaw.content` in `run.json` for the actual replies. These may contain sensitive output. The adapter treats `produces` names as instructions and never creates files from model-generated paths. It sends no client tools, follows no redirects and makes no fallback provider calls. An HTTP error, incomplete answer, missing token usage or timeout stops execution and writes a failed trace.

## Scope and verification

- Live runs support text steps. Tool declarations, wallet or HTTP 402 settlement and malformed semantic criteria fail before dispatch. The older browser, coding and research Loopfiles illustrate planned tool integrations. Use `gateway-loop.yaml` for the current live path.
- `steps:all_executed` checks that all steps returned completed responses. It makes no quality judgment. Other filesystem checks need an explicit `--work-dir` and use INFINI's verifier. Use a trusted work directory. Live text runs reject shell checks (`:exit_zero`) before contacting the Gateway.
- Each semantic check receives its own stateless Gateway turn with the objective and step outputs. It must return one JSON number from 0 to 100. Each comparator must pass and the mean must reach `confidence_threshold`. These turns consume the same token, time and dollar budgets as the steps. A malformed judgment fails the run.
- The adapter records reported input and output tokens and elapsed time. Dollar estimates use the CLI live engine's rates of $3 per million input tokens and $15 per million output tokens. Check actual charges with the configured provider. A completed call can cross a budget threshold before the runner can stop subsequent steps.
- A run uses the lower of `--max-iterations` and the Loopfile's iteration limit. Failed Gateway calls stop immediately. The runner never resubmits a failed call automatically. It honors `budget_remaining<N%`, `tokens>=N`, `minutes>=N`, `dollars>=N` (or `cost>=N`), `confidence>=N` and `stagnation>=N`. A confidence stop with failing checks stays unverified. Unknown predicates are rejected before any calls.
