"""Exercise the Codex adapter directly, not the reference mock runner."""

import json
import sys
from pathlib import Path

import pytest
import yaml
from infini.parse import ParseError
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
# The adapters live outside the installable CLI package.
sys.path.insert(0, str(ROOT))
try:
    from adapters import codex
finally:
    sys.path.pop(0)

CASES = sorted((ROOT / "tests").glob("*/*/Loopfile.yaml"))


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.parent.name)
def test_parse_corpus(case):
    loop = codex.CodexAdapter().parse(case.read_text())
    assert loop.name == case.parent.name
    assert loop.steps


def test_invalid_loop():
    with pytest.raises(ParseError):
        codex.CodexAdapter().parse("STEPS: []")


@pytest.fixture
def source():
    return yaml.safe_load(
        (ROOT / "tests/conformance/parallel-loop/Loopfile.yaml").read_text()
    )


@pytest.mark.parametrize(
    "fault",
    [
        "unknown step",
        "unknown agent",
        "cycle",
        "duplicate step",
        "duplicate agent",
        "duplicate artifact",
        "duplicate dependency",
    ],
)
def test_ambiguous_bindings(source, fault):
    first = source["STEPS"][0]
    if fault == "unknown step":
        first["depends_on"] = ["absent"]
    elif fault == "unknown agent":
        first["uses"] = "absent"
    elif fault == "cycle":
        first["depends_on"] = ["s3"]
    elif fault == "duplicate step":
        source["STEPS"].append(first.copy())
    elif fault == "duplicate dependency":
        source["STEPS"][1]["depends_on"] = ["s1", "s1"]
    elif fault == "duplicate agent":
        source["AGENTS"].append(source["AGENTS"][0].copy())
    else:
        first["produces"] *= 2
    with pytest.raises(ParseError, match=fault):
        codex.CodexAdapter().parse(yaml.safe_dump(source))


@pytest.fixture
def join(source):
    # Two branches can legitimately emit artifacts with identical names.
    source["STEPS"][1]["produces"] = ["version"]
    source["STEPS"][2]["produces"] = ["version"]
    source["STEPS"][-1]["depends_on"] = ["s2a", "s2b"]
    source["STEPS"].reverse()
    return codex.CodexAdapter().parse(yaml.safe_dump(source))


LEFT = {"step": "s2a", "artifacts": {"version": "1.2.0"}}
RIGHT = {"step": "s2b", "artifacts": {"version": "1.2.1"}}


def test_join_uses_step_identity_not_input_order(join):
    prompt = codex.prompt_for(join, "s3", [RIGHT, LEFT])
    assert prompt == codex.prompt_for(join, "s3", [LEFT, RIGHT])
    assert "1.2.0" in prompt and "1.2.1" in prompt
    assert "merge_results" in prompt and "input.json" not in prompt
    validator = Draft202012Validator(codex.schema_for(join, "s2a"))
    assert validator.is_valid(LEFT)
    assert not validator.is_valid(RIGHT)
    assert not validator.is_valid(dict(LEFT, extra=True))


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [LEFT, LEFT],
        [LEFT, RIGHT, {"step": "s1"}],
        [LEFT, None],
        [LEFT, dict(RIGHT, artifacts={})],
        [LEFT, dict(RIGHT, artifacts={"version": 12})],
        [LEFT, dict(RIGHT, artifacts={"version": "2", "other": "extra"})],
    ],
)
def test_bad_inputs_never_produce_a_prompt(join, bad):
    with pytest.raises(ValueError):
        codex.prompt_for(join, "s3", bad)


def test_command_step_is_not_a_prompt(source):
    source["STEPS"][0]["command"] = "echo hello"
    loop = codex.CodexAdapter().parse(yaml.safe_dump(source))
    with pytest.raises(ValueError, match="command"):
        codex.prompt_for(loop, "s1", [])


def test_example_cli(tmp_path, capsys):
    from adapters.codex.__main__ import main

    loop = ROOT / "adapters/codex/examples/release.yaml"
    args = [str(loop), "review"]
    main([*args, "--schema"])
    schema = json.loads(capsys.readouterr().out)
    Draft202012Validator.check_schema(schema)
    assert schema["properties"]["artifacts"]["required"] == ["verdict"]
    path = tmp_path / "metadata.json"
    path.write_text('{"step":"metadata","artifacts":{"version":"1.2.0"}}')
    with pytest.raises(SystemExit) as failure:
        main([*args, "--input", str(path)])
    assert failure.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out and "missing results" in captured.err
    tag = tmp_path / "tag.json"
    tag.write_text('{"step":"tag","artifacts":{"version":"1.2.1"}}')
    main([*args, "--input", str(path), "--input", str(tag)])
    prompt = capsys.readouterr().out
    assert "1.2.0" in prompt and "1.2.1" in prompt
    with pytest.raises(SystemExit):
        main([*args, "--check", str(tag)])
    assert "schema" in capsys.readouterr().err
    main([str(loop), "tag", "--check", str(tag)])
    assert "OK" in capsys.readouterr().out


def test_conflicting_json_keys_are_not_silently_overwritten(tmp_path, capsys):
    from adapters.codex.__main__ import main

    result = tmp_path / "tag.json"
    result.write_text('{"step":"tag","artifacts":{"version":"1.0","version":"2.0"}}')
    loop = ROOT / "adapters/codex/examples/release.yaml"
    with pytest.raises(SystemExit):
        main([str(loop), "tag", "--check", str(result)])
    assert "duplicate" in capsys.readouterr().err
