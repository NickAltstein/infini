# Running a Loopfile with Hermes Agent

The CLI talks to the [Hermes Agent API server](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/user-guide/features/api-server.md) on the same machine. It sends one non-streaming Chat Completions request per step and one per semantic check. No Hermes Python dependency is required in the INFINI environment.

## Try the example

From a checkout of this branch, install the CLI and validate the example offline.

```sh
python -m pip install -e .
infini validate adapters/hermes/examples/local-triage.yaml
infini run adapters/hermes/examples/local-triage.yaml --engine hermes --mock -o runs/triage-mock
```

For a live run, configure a Hermes provider and enable the API server (`API_SERVER_ENABLED=true`, with a nonempty `API_SERVER_KEY`). Start `hermes gateway`. In the client environment, supply the same secret as `INFINI_HERMES_KEY`. The client connects directly to `127.0.0.1:8642`. Set `INFINI_HERMES_PORT` if your gateway uses another local port. Keep keys out of the Loopfile.

```sh
infini run adapters/hermes/examples/local-triage.yaml --engine hermes --live -o runs/triage
infini inspect runs/triage
```

The example asks the agent to choose a queue for a spelling correction. Look for `A` (documentation) in `steps[0].extensions.hermes.response` in `runs/triage/run.json`. Its check only verifies execution. It does not grade the classification.

## Execution and verification

- The default is offline. A mock trace has `extensions.hermes.mode = "reference-mock"`. Only `--engine hermes --live` calls the gateway. Missing configuration, partial or empty responses and invalid usage or judge results fail the run.
- Each request contains the objective, role, step name, action, requested outputs and responses from direct dependencies. Steps run in topological order. Each iteration starts with fresh answers. Duplicate IDs, missing dependencies and cycles fail before inference.
- Hermes controls its own model, tools and working directory. Use trusted Loopfiles and review your gateway permissions. The client does not start MCP servers or change gateway policy. It rejects explicit tool lists and governance overrides. The older [growth](examples/governed-growth-loop.yaml), [audit](examples/claim-audit-loop.yaml) and [recovery](examples/recovery-loop.yaml) sketches describe proposed governance features.
- For steps declaring `produces`, point `--work-dir` at the directory shared with the gateway. The flag controls local verification only. Files must appear or change during their step. Syntactic checks use the existing filesystem verifier, which can run commands. Without a working directory only `schema:valid` and `steps:all_executed` can pass.
- Semantic checks send the answers to the same gateway for a separate judgment. Each must pass and the mean confidence must reach the Loopfile threshold. The result depends on the same model that completed the work.
- The trace includes response text. Treat it as private. Token and time limits apply across steps and judging. Dollar limits use the live engine's estimate of $3 per million input tokens and $15 per million output tokens. A request already in progress can exceed a limit. The runner stops before the next call. No payment or escrow is performed by this adapter.
- A gateway error stops the run. INFINI does not automatically retry a live operation whose side effects may already have occurred.

## Tests

```sh
python -m pytest cli/tests/test_hermes.py -q
infini conformance tests/conformance --engine hermes --mock
```

The tests exercise the CLI over loopback HTTP, including live dispatch in `conformance` and `certify`. The shared offline suite checks the simulator. It cannot certify a running gateway.
