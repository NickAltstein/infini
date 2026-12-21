"""Offline, read-only serialized warranty return audit and checker."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path


def records(source: object) -> tuple[list[dict], list[dict]]:
    """Fail closed on malformed records, duplicate identifiers, or unknown fields."""
    if not isinstance(source, dict) or set(source) != {"claims", "scans"}:
        raise ValueError("input must contain exactly claims and scans")

    def validate(rows: object, fields: set[str], identifier: str) -> list[dict]:
        if not isinstance(rows, list):
            raise ValueError(f"{identifier} records must be a list")
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != fields:
                raise ValueError(f"invalid {identifier} record")
            for value in row.values():
                if not isinstance(value, str) or not value or value != value.strip():
                    raise ValueError("identifiers must be nonempty, trimmed strings")
            value = row[identifier]
            if value in seen:
                raise ValueError(f"duplicate {identifier}: {value}")
            seen.add(value)
        return rows

    return (
        validate(source["claims"], {"claim_id", "serial"}, "claim_id"),
        validate(source["scans"], {"scan_id", "claim_id", "serial"}, "scan_id"),
    )


def plan(source: object) -> dict:
    claims, scans = records(source)
    known = {claim["claim_id"] for claim in claims}
    counts = Counter(claim["serial"] for claim in claims)
    by_claim = defaultdict(list)
    orphan = []
    for scan in scans:
        if scan["claim_id"] in known:
            by_claim[scan["claim_id"]].append(scan)
        else:
            orphan.append(scan["scan_id"])
    decisions = []
    for claim in sorted(claims, key=lambda row: row["claim_id"]):
        evidence = by_claim[claim["claim_id"]]
        reasons = []
        if not evidence:
            reasons.append("MISSING_SCAN")
        if len(evidence) > 1:
            reasons.append("MULTIPLE_SCANS")
        if any(scan["serial"] != claim["serial"] for scan in evidence):
            reasons.append("SERIAL_MISMATCH")
        if counts[claim["serial"]] > 1:
            reasons.append("MULTIPLE_CLAIMS")
        decisions.append({
            "claim_id": claim["claim_id"],
            "serial": claim["serial"],
            "status": "HOLD" if reasons else "MATCHED",
            "reasons": sorted(reasons),
            "scan_ids": sorted(scan["scan_id"] for scan in evidence),
        })
    return {"decisions": decisions, "orphan_scan_ids": sorted(orphan)}


def verify(source: object, report: object) -> None:
    """Independently check each proposed decision directly against input rows.

    This deliberately does not call plan(). Lists may be reordered, but every
    source ID, reason and scan witness must be present exactly once.
    """
    claims, scans = records(source)
    if not isinstance(report, dict) or set(report) != {"decisions", "orphan_scan_ids"}:
        raise ValueError("invalid report fields")
    decisions = report["decisions"]
    if not isinstance(decisions, list) or len(decisions) != len(claims):
        raise ValueError("incorrect claim decision count")
    claim_map = {c["claim_id"]: c for c in claims}
    seen = set()

    def exact_strings(actual: object, expected: set[str], label: str) -> None:
        if (
            not isinstance(actual, list)
            or any(not isinstance(item, str) for item in actual)
            or len(actual) != len(expected)
            or set(actual) != expected
        ):
            raise ValueError(f"incorrect {label}")

    for decision in decisions:
        if not isinstance(decision, dict) or set(decision) != {
            "claim_id", "serial", "status", "reasons", "scan_ids"
        }:
            raise ValueError("invalid decision fields")
        cid = decision["claim_id"]
        if not isinstance(cid, str) or cid not in claim_map or cid in seen:
            raise ValueError("unknown or duplicate decision")
        seen.add(cid)
        serial = claim_map[cid]["serial"]
        if decision["serial"] != serial:
            raise ValueError(f"{cid}: incorrect claimed serial")
        witnesses = [s for s in scans if s["claim_id"] == cid]
        exact_strings(decision["scan_ids"], {s["scan_id"] for s in witnesses}, f"{cid} scan IDs")
        required = set()
        if len(witnesses) == 0:
            required.add("MISSING_SCAN")
        if len(witnesses) >= 2:
            required.add("MULTIPLE_SCANS")
        if any(s["serial"] != serial for s in witnesses):
            required.add("SERIAL_MISMATCH")
        if any(c["claim_id"] != cid and c["serial"] == serial for c in claims):
            required.add("MULTIPLE_CLAIMS")
        exact_strings(decision["reasons"], required, f"{cid} reasons")
        if decision["status"] != ("HOLD" if required else "MATCHED"):
            raise ValueError(f"{cid}: incorrect disposition")
    exact_strings(
        report["orphan_scan_ids"],
        {s["scan_id"] for s in scans if s["claim_id"] not in claim_map},
        "orphan scan IDs",
    )


def read_json(path: Path) -> object:
    def no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_keys)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["plan", "verify"])
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        source = read_json(args.source)
        if args.mode == "plan":
            if args.source.resolve() == args.report.resolve():
                raise ValueError("report must not overwrite source")
            result = plan(source)
            # Never overwrite an existing report, including a hard link to input.
            with args.report.open("x", encoding="utf-8") as output:
                json.dump(result, output, indent=2)
                output.write("\n")
        else:
            verify(source, read_json(args.report))
            print("All claim decisions and scan witnesses verified.")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Review rejected: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
