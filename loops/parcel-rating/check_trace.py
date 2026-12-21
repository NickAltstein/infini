"""Compare stable trace fields and require evidence of actual command execution."""
import argparse
import json
from pathlib import Path


def check(trace, expected):
    projection = {k: trace[k] for k in ("outcome", "iterations")}
    projection["steps"] = [{k: step[k] for k in ("id", "status", "artifacts")}
                           for step in trace["steps"]]
    projection["verifications"] = [{k: v[k] for k in ("check", "status")}
                                   for v in trace["verifications"]]
    if projection != expected:
        raise ValueError(f"trace differs from expected/trace.json\n{projection}")
    for result in trace["verifications"]:
        if not (result.get("detail") or "").startswith("exit 0:"):
            raise ValueError("missing command evidence, supply --work-dir to the reference engine")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    golden = Path(__file__).resolve().parent / "expected/trace.json"
    try:
        check(json.loads(args.run.read_text(encoding="utf-8")),
              json.loads(golden.read_text(encoding="utf-8")))
    except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print("Trace verified with both commands executed.")
