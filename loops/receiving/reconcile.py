"""Materialize the receiving Loopfile's three artifacts without a model or network."""

import argparse
import json
from collections import Counter
from pathlib import Path


def key(row):
    return row["route"], row["store"], row["sku"]


def validate(batch):
    if not isinstance(batch, dict) or batch.keys() != {"plan", "loaded", "scans"}:
        raise ValueError("expected plan, loaded and scans")
    for source, rows in batch.items():
        if not isinstance(rows, list) or (source == "plan" and not rows):
            raise ValueError(f"invalid {source} list")
        labels = {"route", "store", "sku"}
        if source == "scans":
            labels.update(("scanner", "event"))
        for index, row in enumerate(rows):
            if (
                not isinstance(row, dict)
                or row.keys() != labels | {"qty"}
                or any(
                    not isinstance(row[k], str) or not row[k].strip() for k in labels
                )
                or type(row["qty"]) is not int
                or row["qty"] <= 0
            ):
                raise ValueError(f"invalid {source} row {index}")
    if len({key(r) for r in batch["plan"]}) != len(batch["plan"]):
        raise ValueError("duplicate store allocation")


def deduplicate(scans):
    events = {}
    for scan in scans:
        previous = events.setdefault((scan["scanner"], scan["event"]), scan)
        if previous != scan:
            raise ValueError("conflicting copies of a scan event")
    return [events[event] for event in sorted(events)]


def quantities(rows):
    counts = Counter()
    for row in rows:
        counts[key(row)] += row["qty"]
    return counts


def compare(plan, loaded, scans):
    target, load, dock = map(quantities, (plan, loaded, scans))
    lines = []
    for item in sorted(target.keys() | load.keys() | dock.keys()):
        route, store, sku = item
        lines.append(
            {
                "route": route,
                "store": store,
                "sku": sku,
                "planned": target[item],
                "loaded": load[item],
                "received": dock[item],
            }
        )
    return lines


def triage(lines):
    exceptions = []
    for row in lines:
        loading_delta = row["loaded"] - row["planned"]
        receiving_delta = row["received"] - row["loaded"]
        if loading_delta or receiving_delta:
            exceptions.append(
                {
                    **row,
                    "loading_delta": loading_delta,
                    "receiving_delta": receiving_delta,
                }
            )
    return {"status": "review" if exceptions else "matched", "exceptions": exceptions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shipment", type=Path)
    parser.add_argument("output", type=Path, help="new directory for one shipment")
    args = parser.parse_args()
    try:
        batch = json.loads(args.shipment.read_text(encoding="utf-8"))
        validate(batch)
        scans = deduplicate(batch["scans"])
        lines = compare(batch["plan"], batch["loaded"], scans)
        artifacts = {"scans": scans, "lines": lines, "review": triage(lines)}
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in artifacts.items():
            path = args.output / f"{name}.json"
            path.write_text(
                json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
