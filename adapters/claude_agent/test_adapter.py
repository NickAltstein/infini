"""Exercise the adapter directly. The CLI mock runner uses the reference engine."""

from pathlib import Path

import pytest
import yaml
from infini.parse import ParseError
from jsonschema import ValidationError

from . import ADAPTER

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1] / "tests"
EXAMPLE = (HERE / "examples" / "Loopfile.yaml").read_text(encoding="utf-8")


@pytest.mark.parametrize("suite", ["conformance", "corpus"])
def test_parse_suite(suite):
    files = sorted((TESTS / suite).glob("*/Loopfile.yaml"))
    assert files
    for path in files:
        source = path.read_text(encoding="utf-8")
        loop = ADAPTER().parse(source)
        expected = yaml.safe_load(source)
        assert loop.raw == expected
        assert list(loop.raw) == list(expected)


def test_schema_error_identifies_field():
    with pytest.raises(ParseError) as exc:
        ADAPTER().parse(EXAMPLE.replace("minutes: 1", "minutes: 0"))
    assert exc.value.errors[0]["path"] == ["BUDGET", "minutes"]


@pytest.fixture
def request_spec():
    adapter = ADAPTER()
    return adapter.request(adapter.parse(EXAMPLE), "inform")


def test_real_sdk_options(request_spec):
    sdk = pytest.importorskip("claude_agent_sdk")
    options = request_spec.options()
    assert isinstance(options, sdk.ClaudeAgentOptions)
    assert options.model == "haiku"
    assert options.tools == [] and options.setting_sources == []
    assert "lift access" in request_spec.prompt
    assert "spoken announcement" in request_spec.prompt
    assert options.output_format["type"] == "json_schema"
    schema = options.output_format["schema"]
    assert schema["required"] == ["display.txt", "announcement.txt"]
    assert schema["additionalProperties"] is False


def test_sdk_result(request_spec):
    sdk = pytest.importorskip("claude_agent_sdk")
    data = {"announcement.txt": "Use platform 4.", "display.txt": "Platform 4"}
    result = sdk.ResultMessage(
        subtype="success",
        is_error=False,
        duration_ms=1,
        duration_api_ms=0,
        num_turns=1,
        session_id="fixture",
        structured_output=data,
    )
    assert request_spec.artifacts(result) == data
    assert list(request_spec.artifacts(result)) == ["display.txt", "announcement.txt"]
    for invalid in [None, {}, {**data, "extra": ""}, {**data, "display.txt": 4}]:
        result.structured_output = invalid
        with pytest.raises(ValidationError):
            request_spec.artifacts(result)
    result.structured_output = data
    result.terminal_reason = "aborted_streaming"
    with pytest.raises(ValueError, match="successful"):
        request_spec.artifacts(result)
    result.terminal_reason = None
    result.is_error = True
    with pytest.raises(ValueError, match="successful"):
        request_spec.artifacts(result)


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"uses": "missing"}, "agent"),
        ({"command": "echo hello"}, "Commands"),
        ({"depends_on": ["previous"]}, "dependencies"),
        ({"produces": []}, "produces"),
        ({"produces": ["a", "a"]}, "produces"),
        ({"produces": [" "]}, "produces"),
    ],
)
def test_unsupported_steps_still_parse(change, reason):
    data = yaml.safe_load(EXAMPLE)
    data["STEPS"][0].update(change)
    loop = ADAPTER().parse(yaml.safe_dump(data))
    with pytest.raises(ValueError, match=reason):
        ADAPTER().request(loop, "inform")


def test_no_implicit_model_fallback():
    loop = ADAPTER().parse(EXAMPLE.replace("haiku", "custom"))
    with pytest.raises(ValueError, match="model tier"):
        ADAPTER().request(loop, "inform")


def test_mcp_is_not_forwarded():
    source = (TESTS / "conformance/mcp-loop/Loopfile.yaml").read_text(encoding="utf-8")
    loop = ADAPTER().parse(source)
    with pytest.raises(ValueError, match="tools"):
        ADAPTER().request(loop, loop.steps[0].id)


@pytest.mark.parametrize("section", ["STEPS", "AGENTS"])
def test_ambiguous_bindings(section):
    data = yaml.safe_load(EXAMPLE)
    data[section].append(data[section][0].copy())
    loop = ADAPTER().parse(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="Expected one"):
        ADAPTER().request(loop, "inform")
