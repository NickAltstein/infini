"""Prepare or independently check a shipment review queue in the current directory."""

import argparse
import json
import sys
from collections import defaultdict, deque
from graphlib import TopologicalSorter
from pathlib import Path


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def read(name):
    data = json.loads(
        Path(name).read_text(encoding="utf-8"), object_pairs_hook=unique_keys
    )
    if not isinstance(data, dict):
        raise TypeError(f"{name} must contain an object")
    return data


def identifier(value):
    return isinstance(value, str) and value != "" and value.strip() == value


def snapshot():
    data = read("snapshot.json")
    root, parents, shipments = data["flagged"], data["parents"], data["shipments"]
    if not isinstance(parents, dict) or not isinstance(shipments, dict):
        raise TypeError("expected lot and shipment maps")
    if not identifier(root) or root not in parents:
        raise ValueError("unknown flagged lot")
    for lot, inputs in parents.items():
        if not identifier(lot) or not isinstance(inputs, list):
            raise ValueError(f"invalid lot: {lot}")
        if any(not identifier(p) or p not in parents for p in inputs):
            raise ValueError(f"unknown parent for {lot}")
    # Reject cycles even outside the affected branch.
    TopologicalSorter(parents).prepare()
    for key, row in shipments.items():
        if (
            not identifier(key)
            or not isinstance(row, dict)
            or set(row) != {"lot", "destination", "units"}
        ):
            raise ValueError(f"invalid shipment: {key}")
        if (
            not identifier(row["lot"])
            or row["lot"] not in parents
            or not identifier(row["destination"])
        ):
            raise ValueError(f"invalid lot or destination: {key}")
        if type(row["units"]) is not int or row["units"] <= 0:
            raise ValueError(f"invalid units: {key}")
    return root, parents, shipments


def prepare(root, parents, shipments):
    children = defaultdict(list)
    for lot in sorted(parents):
        for parent in parents[lot]:
            children[parent].append(lot)
    scope = {root: None}
    pending = deque([root])
    while pending:
        parent = pending.popleft()
        for child in children[parent]:
            if child not in scope:
                scope[child] = parent
                pending.append(child)

    review = {key: row for key, row in shipments.items() if row["lot"] in scope}
    for name, data in [("scope.json", scope), ("review.json", review)]:
        Path(name).write_text(
            json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


def check(root, parents, shipments):
    scope, review = read("scope.json"), read("review.json")
    if root not in scope or scope[root] is not None:
        raise ValueError("missing or invalid root")
    # In a DAG, every witnessed chain must end at the sole permitted root.
    for lot, witness in scope.items():
        if lot != root and (
            witness not in parents.get(lot, []) or witness not in scope
        ):
            raise ValueError(f"invalid witness for {lot}")
    for lot, inputs in parents.items():
        if lot not in scope and any(parent in scope for parent in inputs):
            raise ValueError(f"missing descendant: {lot}")

    for key, row in shipments.items():
        if (row["lot"] in scope) != (key in review):
            raise ValueError(f"wrong inclusion: {key}")
    for key, row in review.items():
        if (
            key not in shipments
            or row != shipments[key]
            or type(row["units"]) is not int
        ):
            raise ValueError(f"unexpected or altered shipment: {key}")
    print(f"Checked {len(scope)} lots in scope, {len(review)} shipments for review")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "check"])
    action = parser.parse_args().action
    try:
        (prepare if action == "prepare" else check)(*snapshot())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"lot-trace: {exc}")
