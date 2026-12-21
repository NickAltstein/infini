"""Reconcile parcel base charges using integers, without network or model calls."""
import argparse
import json
import math
import re
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact_keys(obj, keys, path):
    require(type(obj) is dict and set(obj) == set(keys.split()),
            f"{path} requires exactly {keys}")


def integer(value, path, minimum=1):
    require(type(value) is int and value >= minimum, f"{path} must be an integer >= {minimum}")
    return value


def identifier(value, path):
    require(type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value),
            f"{path} must be a short ID without spaces")
    return value


def index(data):
    exact_keys(data, "tariff cartons lines", "invoice")
    tariff = data["tariff"]
    exact_keys(tariff, "currency cm3_per_kg step_g cents_per_step", "tariff")
    require(tariff["currency"] == "USD", "only USD cents supported")
    for key in ("cm3_per_kg", "step_g", "cents_per_step"):
        integer(tariff[key], key)
    groups = {}
    for kind in ("cartons", "lines"):
        require(type(data[kind]) is list, f"{kind} must be a list")
        for i, row in enumerate(data[kind]):
            path = f"{kind}[{i}]"
            exact_keys(row, "shipment carton grams cm" if kind == "cartons" else "shipment cents", path)
            sid = identifier(row["shipment"], path + ".shipment")
            group = groups.setdefault(sid, {"cartons": {}, "charges": []})
            if kind == "lines":
                group["charges"].append(integer(row["cents"], path + ".cents", 0))
                continue
            key = identifier(row["carton"], path + ".carton")
            require(key not in group["cartons"], f"duplicate carton {sid}/{key}")
            dims = row["cm"]
            require(type(dims) is list and len(dims) == 3, f"{path}.cm needs three dimensions")
            group["cartons"][key] = {
                "grams": integer(row["grams"], path + ".grams"),
                "cm3": math.prod(integer(x, path + ".cm") for x in dims),
            }
    require(groups, "no rows")
    for group in groups.values():
        group["charges"].sort()
    return {"tariff": tariff, "shipments": groups}


def ceil_div(n, d):
    return (n + d - 1) // d


def rate(indexed):
    tariff = indexed["tariff"]
    divisor = tariff["cm3_per_kg"]
    quantum = tariff["step_g"] * divisor
    weights = {}
    for sid, group in indexed["shipments"].items():
        if not group["cartons"]:
            continue
        # Both numerators are grams times divisor. Round only at the billing boundary.
        actual = dimensional = billable = 0
        evidence = {}
        for key, carton in group["cartons"].items():
            a, d = carton["grams"] * divisor, carton["cm3"] * 1000
            actual += a
            dimensional += d
            billable += max(a, d)
            basis = "tie" if a == d else ("scale" if a > d else "volume")
            evidence[key] = {"basis": basis, "steps": ceil_div(max(a, d), quantum)}
        weights[sid] = {
            "cartons": evidence,
            "contract_steps": sum(c["steps"] for c in evidence.values()),
            "round_once_steps": ceil_div(billable, quantum),
            "pool_first_steps": ceil_div(max(actual, dimensional), quantum),
        }
    return weights


def reconcile(indexed, weights):
    price = indexed["tariff"]["cents_per_step"]
    decisions = {}
    over = under = matched = held = 0
    for sid, group in indexed["shipments"].items():
        charges = group["charges"]
        reasons = []
        if sid not in weights:
            reasons.append("no_manifest")
        if not charges:
            reasons.append("no_charge")
        elif len(charges) > 1:
            reasons.append("multiple_charges")
        if reasons:
            decisions[sid] = {"status": "hold", "reasons": reasons}
            held += 1
            continue
        amounts = weights[sid]
        due = price * amounts["contract_steps"]
        delta = charges[0] - due
        over += max(delta, 0)
        under += max(-delta, 0)
        matched += int(delta == 0)
        decisions[sid] = {
            "status": "match" if delta == 0 else ("over" if delta > 0 else "under"),
            "expected_cents": due, "billed_cents": charges[0], "delta_cents": delta,
            "also_fits": [rule for rule in ("round_once", "pool_first")
                          if delta and price * amounts[rule + "_steps"] == charges[0]],
        }
    return {
        "shipments": decisions,
        "summary": {
            "currency": indexed["tariff"]["currency"], "held": held, "matched": matched,
            "disputed": len(decisions) - held - matched,
            "over_cents": over, "under_cents": under, "net_cents": over - under,
            "review_required": bool(held or over or under),
        },
    }


def audit(data):
    indexed = index(data)
    weights = rate(indexed)
    return {"index.json": indexed, "weights.json": weights,
            "review.json": reconcile(indexed, weights)}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, f"duplicate JSON key {k}")
        obj[k] = v
    return obj


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoice", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path, help="write all three artifacts into a new directory")
    mode.add_argument("--check", type=Path, help="compare with an existing artifact directory")
    parser.add_argument("--fail-on-review", action="store_true", help="return 1 for unresolved rows")
    args = parser.parse_args()
    try:
        result = audit(read(args.invoice))
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, obj in result.items():
            encoded = json.dumps(obj, sort_keys=True, indent=2)
            if args.out:
                (args.out / name).write_text(encoded + "\n", encoding="utf-8")
            if args.check:
                expected = json.dumps(read(args.check / name), sort_keys=True, indent=2)
                require(encoded == expected, f"mismatch in {name}")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    review = result["review.json"]
    if args.check:
        print("All three parcel evidence files match.")
    else:
        print(json.dumps(review, sort_keys=True, indent=2))
    return 1 if args.fail_on_review and review["summary"]["review_required"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
