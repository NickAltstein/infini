"""Offline prompt, output schema and result checks for a single Codex step."""

import argparse
import json
from pathlib import Path

from infini.parse import ParseError

from . import CodexAdapter, check_result, prompt_for, schema_for


def _read_result(path: Path) -> dict:
    def unique_pairs(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError(f"{path}: duplicate JSON key")
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("loopfile", type=Path)
    parser.add_argument("step")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--schema", action="store_true", help="print the Codex output schema"
    )
    mode.add_argument(
        "--check", type=Path, help="check a final JSON message for this step"
    )
    mode.add_argument(
        "--input",
        type=Path,
        action="append",
        default=[],
        help="predecessor JSON result (repeat for each direct dependency)",
    )
    args = parser.parse_args(argv)
    try:
        loop = CodexAdapter().parse(args.loopfile.read_text(encoding="utf-8"))
        if args.schema:
            print(json.dumps(schema_for(loop, args.step), indent=2))
        elif args.check:
            check_result(loop, args.step, _read_result(args.check))
            print(f"{args.step}: OK (shape only)")
        else:
            results = [_read_result(p) for p in args.input]
            print(prompt_for(loop, args.step, results))
    except (OSError, ParseError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
