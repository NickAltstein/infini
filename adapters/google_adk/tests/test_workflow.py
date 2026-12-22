"""Exercise real ADK nodes and joins. No LLM calls or external tools."""

import asyncio
from graphlib import CycleError
from pathlib import Path

import pytest

from adapters.google_adk import ADAPTER

pytest.importorskip("google.adk")

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/captions.yaml"


def test_caption_example():
    from adapters.google_adk.examples.captions import SAMPLE, check

    assert asyncio.run(check(SAMPLE)) == {"overlaps": [2], "long_lines": [3]}
    assert asyncio.run(check([(0, 1, "a"), (1, 2, "b")])) == {
        "overlaps": [],
        "long_lines": [],
    }


def test_forward_references_and_join_once():
    from google.adk.runners import InMemoryRunner

    loop = ADAPTER().parse(EXAMPLE.read_text())
    loop.steps.reverse()
    seen = []

    async def collect(inputs):
        seen.append(list(inputs))
        return inputs

    workflow = ADAPTER().bind(
        loop,
        {
            ("editor", "read_cues"): lambda inputs: {"root": len(inputs)},
            ("checker", "check_times"): lambda i: [i["cues"]["root"]],
            ("checker", "check_width"): lambda i: [i["cues"]["root"] + 1],
            ("editor", "collect_findings"): collect,
        },
    )

    async def run():
        async with InMemoryRunner(node=workflow, app_name="test_loop") as runner:
            return await runner.run_debug("begin", quiet=True)

    assert asyncio.run(run())[-1].output == {"timing": [0], "text": [1]}
    assert seen == [["timing", "text"]]


@pytest.mark.parametrize(
    ("field", "new", "message"),
    [
        ("id", "timing", "Duplicate step"),
        ("uses", "missing", "unknown agent"),
        ("action", "unbound", "no handler"),
        ("depends_on", ["missing"], "unknown dependency"),
        ("depends_on", ["text", "text"], "duplicate dependency"),
        ("retry", {"max": 2}, "retry"),
    ],
)
def test_invalid_bindings_fail_before_any_action(field, new, message):
    loop = ADAPTER().parse(EXAMPLE.read_text())
    handlers = {(s.uses, s.action): pytest.fail for s in loop.steps}
    setattr(loop.steps[-1], field, new)
    with pytest.raises(ValueError, match=message):
        ADAPTER().bind(loop, handlers)


def test_cycle_rejected():
    loop = ADAPTER().parse(EXAMPLE.read_text())
    loop.steps[0].depends_on = ["report"]
    handlers = {(s.uses, s.action): pytest.fail for s in loop.steps}
    with pytest.raises(CycleError):
        ADAPTER().bind(loop, handlers)


def test_independent_outputs_preserve_step_ids():
    from google.adk.runners import InMemoryRunner

    loop = ADAPTER().parse(EXAMPLE.read_text())
    loop.steps.pop()

    async def timing(inputs):
        return [inputs["cues"]["start"]]

    workflow = ADAPTER().bind(
        loop,
        {
            ("editor", "read_cues"): lambda _: {"start": 2},
            ("checker", "check_times"): timing,
            ("checker", "check_width"): lambda _: {"characters": 40},
        },
    )

    async def run():
        async with InMemoryRunner(node=workflow, app_name="test_leaves") as runner:
            return await runner.run_debug("begin", quiet=True)

    result = asyncio.run(run())[-1].output
    assert result == {"timing": [2], "text": {"characters": 40}}
    assert list(result) == ["timing", "text"]
