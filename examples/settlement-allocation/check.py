"""Reconcile a proposed rebate against one approved batch of USD cents."""

import json
import sys
from pathlib import Path


def unique_keys(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate JSON key")
    return record


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def reconcile(batch, draft):
    if not isinstance(batch, dict) or batch.keys() != {"total_cents", "weights"}:
        raise ValueError("expected total_cents and weights")
    total, weights = batch["total_cents"], batch["weights"]
    if type(total) is not int or total < 0:
        raise ValueError("total_cents must be a nonnegative integer")
    if not isinstance(weights, dict) or not weights:
        raise ValueError("expected at least one merchant")
    if any(
        not key.strip() or type(w) is not int or w <= 0 for key, w in weights.items()
    ):
        raise ValueError("expected nonblank merchant IDs and positive integer weights")
    if not isinstance(draft, dict) or draft.keys() != weights.keys():
        raise ValueError("merchant IDs differ from the approved batch")
    if any(type(v) is not int or v < 0 for v in draft.values()):
        raise ValueError("draft amounts must be nonnegative integer cents")

    denominator = sum(weights.values())
    cents, remainder = {}, {}
    for key, weight in weights.items():
        cents[key], remainder[key] = divmod(total * weight, denominator)
    # The approved tie-break must survive changes in input row order.
    ranking = sorted(weights, key=lambda key: (-remainder[key], key))
    for key in ranking[: total - sum(cents.values())]:
        cents[key] += 1
    errors = [
        f"{key}: expected {cents[key]}, got {draft[key]}"
        for key in ranking
        if cents[key] != draft[key]
    ]
    if errors:
        raise ValueError("; ".join(errors))


if __name__ == "__main__":
    try:
        reconcile(load(Path("batch.json")), load(Path("draft.json")))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    print("All merchant amounts match the approved split.")
