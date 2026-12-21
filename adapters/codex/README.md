# Codex: prepare a step for `codex exec`

The release example has two branches that both produce `version`. A flat
artifact map can overwrite one version and make a mismatched release look
ready. This adapter keeps each result under its producing step ID. It emits
a prompt and a strict output schema for one step at a time. Nothing is sent
to a model, no shell command is run and artifact names are never paths.

## Try the handoff offline

From the repository root, with Python 3.11+ and `python -m pip install -e ./cli`:

```sh
loop=adapters/codex/examples/release.yaml
work=$(mktemp -d)
python -m adapters.codex "$loop" metadata
python -m adapters.codex "$loop" review --schema > "$work/schema.json"

# Example final messages, not model runs. Both artifacts are named version.
printf '%s\n' '{"step":"metadata","artifacts":{"version":"1.2.0"}}' > "$work/wheel.json"
printf '%s\n' '{"step":"tag","artifacts":{"version":"1.2.1"}}' > "$work/tag.json"
python -m adapters.codex "$loop" review --input "$work/tag.json" --input "$work/wheel.json" > "$work/prompt.txt"
```

Inspect `prompt.txt`: the review sees `metadata.version` and `tag.version`
under `inputs`. A reviewer should hold this release. Omit either input and
the command exits with status 2, naming the missing step. Extra, duplicate
and malformed results also fail before a prompt is printed.

## Optional: use the Codex CLI yourself

Review the prompt and use a trusted, non-sensitive checkout. This separate
command requires [Codex CLI](https://github.com/openai/codex), authentication
and may incur charges. It sends context to your configured provider.

```sh
codex exec --ephemeral --sandbox read-only --output-schema "$work/schema.json" \
  --output-last-message "$work/review.json" - < "$work/prompt.txt" &&
python -m adapters.codex "$loop" review --check "$work/review.json"
```

Use the final JSON message, not the event stream. `--check` tests shape, not
truth or provenance. Inputs must come from the intended run: a stale result
with the same step ID and fields cannot be distinguished. Review untrusted
input text before sending it to any agent.

## Scope

Only `parse_loopfile` is declared. `CodexAdapter().parse(yaml_text)` uses the
INFINI parser and rejects ambiguous names, missing references and cycles.
Command steps cannot be exported as prompts or used as input results.
This is not an `infini run`
engine: it does not execute tools, select models, enforce budgets, retry or
perform Loopfile verification. The stock mock certifier runs the reference
engine; test the adapter directly with:

```sh
python -m pytest cli/tests/test_codex_adapter.py -q
```

MIT. Uses the INFINI CLI parser and targets OpenAI Codex CLI structured output.
