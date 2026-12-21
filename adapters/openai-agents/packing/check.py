"""Reconcile the example order locally. Only files in the output directory change."""

import json
import sys
from collections import Counter
from pathlib import Path

from infini.mock import MockResult
from infini.openai_agents import OpenAIAgentsAdapter

ORDER = Counter(mug=3, bowl=1, plate=2)
SCANS = [["mug", "plate", "bowl"], ["plate", "mug", "cup"]]


def reconcile(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    counts = output / "counts.json"
    issues = output / "exceptions.json"

    def pack(*, action, **step):
        if action == "count_scans":
            data = Counter(sku for box in SCANS for sku in box)
            target = counts
        elif action == "compare_order":
            actual = Counter(json.loads(counts.read_text()))
            data = {"missing": ORDER - actual, "surplus": actual - ORDER}
            target = issues
        else:
            raise ValueError(f"Unknown packing step {action}")
        target.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        return MockResult([target.name], 0, 0, 0, 0)

    adapter = OpenAIAgentsAdapter(handler=pack)
    loop = adapter.parse(Path(__file__).with_name("Loopfile.yaml").read_text())
    trace = adapter.run(loop, output_dir=output, working_dir=output, verbose=False)
    if trace.outcome != "verified":
        raise RuntimeError(f"Reconciliation failed. See {output / 'run.json'}")
    return json.loads(issues.read_text())


if __name__ == "__main__":
    print(json.dumps(reconcile(Path(sys.argv[1])), sort_keys=True))
