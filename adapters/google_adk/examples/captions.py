"""Run from a checkout with python -m adapters.google_adk.examples.captions."""

import asyncio
import json
from pathlib import Path

from google.adk.runners import InMemoryRunner

from adapters.google_adk import GoogleADKAdapter

# (start_ms, end_ms, caption), in start-time order. Cues are numbered from 1.
SAMPLE = [
    (0, 1400, "[Rain on the windows]"),
    (1300, 2000, "[A knock]"),
    (2300, 4900, "[The window rattles as the train leaves the station]"),
]


def overlaps(inputs):
    last_end = 0
    bad = []
    for number, (start, end, _) in enumerate(inputs["cues"], 1):
        if start < last_end:
            bad.append(number)
        last_end = max(end, last_end)
    return bad


def long_lines(inputs):
    return [
        number
        for number, (_, _, text) in enumerate(inputs["cues"], 1)
        if any(len(line) > 42 for line in text.splitlines())
    ]


async def check(cues):
    adapter = GoogleADKAdapter()
    loop = adapter.parse(Path(__file__).with_suffix(".yaml").read_text())
    workflow = adapter.bind(
        loop,
        {
            ("editor", "read_cues"): lambda _: cues,
            ("checker", "check_times"): overlaps,
            ("checker", "check_width"): long_lines,
            ("editor", "collect_findings"): lambda results: {
                "overlaps": results["timing"],
                "long_lines": results["text"],
            },
        },
    )
    async with InMemoryRunner(node=workflow, app_name="captions") as runner:
        events = await runner.run_debug("check", quiet=True)
        return events[-1].output


if __name__ == "__main__":
    print(json.dumps(asyncio.run(check(SAMPLE)), sort_keys=True))
