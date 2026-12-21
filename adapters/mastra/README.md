# Running Loopfiles with Mastra

This adapter executes the dependency graph with [Mastra Workflows](https://mastra.ai/docs/workflows/overview).
Agent output and prices are local simulations. It needs no API key.

## Try it

Use an editable source checkout, Python 3.11+ and Node.js 22.13+.

```sh
python -m pip install -e './cli[dev]'
npm ci --ignore-scripts --prefix adapters/mastra
infini run adapters/mastra/examples/release-loop.yaml --engine mastra --mock --sign -o runs/release
infini inspect runs/release
```

The release example puts the report before its prerequisites in the YAML.
The trace should show `manifest`, then the `license` and `runtime` branches,
then `publish`. Check the last step's `extensions.mastra.receipt.inputs`
for both `license.json` and `runtime.json`. Every step in the iteration
carries the same Mastra run ID.

Two more examples exercise file checks and repeated verification.

```sh
infini run adapters/mastra/examples/package-loop.yaml --engine mastra --work-dir adapters/mastra -o runs/package
infini run adapters/mastra/examples/brief-loop.yaml --engine mastra -o runs/brief
```

The package preflight checks the actual manifest and lockfile in the supplied
directory. Point it at an empty directory to see an unverified result and a
nonzero exit. The brief uses a seeded mock judge and stops after at most
two iterations. Only use trusted input for local file checks.

## Execution boundaries

* Python validates the schema, agent references and dependency graph. It
  groups ready nodes into layers. Each iteration starts a Node process with
  a 60-second timeout. A single node becomes a Mastra `.then()` step and
  independent siblings use `.parallel()`. Each step reads its dependencies
  via `getStepResult`, including dependencies in earlier layers.
* The offline agent emits a JSON receipt with the action and input artifact
  names. Output names are virtual. The worker never executes a Loopfile
  command or writes to an artifact path. The CLI checkpoints each completed
  step to `run.json`. It uses INFINI's mock cost estimates, with a shared
  integer balance for each parallel group and prior spend carried forward.
  An unaffordable step stops new work and yields `budget_exceeded`.
* Without `--work-dir`, syntactic verification checks current-iteration
  receipts. The citation predicate checks mock source references only.
  With `--work-dir`, INFINI checks real files. Shell checks are disabled.
  Semantic checks use the mock judge. Conformance uses deterministic scores.
* The adapter supports signed inspection through the existing CLI signer
  and verifier. To pin a known signer, pass `expected_pubkey_hex` to
  `MastraAdapter().inspect("runs/release", expected_pubkey_hex=...)`.
  The general `infini inspect` command also displays unsigned traces.
* Live inference, MCP execution, persistent agent memory, retry backoff
  scheduling, replay and diff are outside this adapter. The CLI rejects
  `--live` and `--plan` with this engine. A missing Node installation or
  missing dependencies fail the run instead of using the reference engine.

## Reproduce the checks

```sh
python -m pytest cli/tests/test_mastra_adapter.py -q
infini conformance tests/conformance --engine mastra --mock
infini certify adapters/mastra --mock
python ci/generate_matrix.py
```

The tests check the engine identity and Mastra run IDs in both sets of traces.
The certification report counts supported capabilities separately from suite
passes. The MCP and memory fixtures exercise their mock graphs only.

MIT. Contributed by [windsup516](https://github.com/windsup516) with OpenAI
Codex assistance. Uses the INFINI parser, verifier, pricing and trace helpers
and the Mastra team's `@mastra/core` workflow runtime.
