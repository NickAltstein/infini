"""Run the reference engine with real local checks and compare the stable trace fields."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from infini.engine import run
from infini.parse import parse_file


def main():
    root = Path(__file__).resolve().parent
    loop = parse_file(root / "Loopfile.yaml")
    with TemporaryDirectory() as out:
        trace = run(loop, out, mock=True, working_dir=root, verbose=False)
    observed = {
        "outcome": trace.outcome,
        "iterations": trace.iterations,
        "steps": [s.id for s in trace.steps],
        "checks": [v.status for v in trace.verifications],
    }
    expected = json.loads((root / "expected/trace.json").read_text(encoding="utf-8"))
    if observed != expected:
        for result in trace.verifications:
            if result.status != "pass":
                print(result.check, result.detail)
        raise SystemExit(f"Unexpected trace: {observed}")
    print(json.dumps(observed))


if __name__ == "__main__":
    main()
