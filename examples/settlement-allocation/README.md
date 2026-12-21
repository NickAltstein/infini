# Who gets the last cent?

A marketplace has a $100 promotional rebate to split between three stores
with equal qualifying sales. The approved policy awards the leftover cent
to the first merchant ID in ascending order. A vendor export gives it to
the first row instead. Both files add up to $100.

| Merchant in source order | Approved cents | Incorrect export |
| --- | ---: | ---: |
| store-c | 3333 | 3334 |
| store-a | 3334 | 3333 |
| store-b | 3333 | 3333 |
| Total | 10000 | 10000 |

Use this check before releasing a single USD batch. Keep the approved
`batch.json` under separate control from the proposed `draft.json`.
The synthetic files here contain no accounts or payment instructions.

## Reproduce the decision

From the repository root with the INFINI CLI installed, use a disposable
copy so the negative case leaves the original draft intact.

```bash
work=$(mktemp -d)
cp examples/settlement-allocation/{check.py,batch.json,draft.json,Loopfile.yaml} "$work/"
infini validate "$work/Loopfile.yaml"
infini run "$work/Loopfile.yaml" --mock --work-dir "$work" -o "$work/good"
echo '{"store-a":3333,"store-b":3333,"store-c":3334}' > "$work/draft.json"
infini run "$work/Loopfile.yaml" --mock --work-dir "$work" -o "$work/bad"
```

The agents are simulated. Both drafts are supplied by the caller.
`--work-dir` makes the verifier execute the local Python check on those
files. Review the command in the Loopfile before running it. Compare
`verifications` in the two run.json files. The first run is verified.
The second is unverified and identifies both discrepancies.

```text
store-a: expected 3334, got 3333; store-c: expected 3333, got 3334
```

## Allocation policy

Multiply the pool in cents by each positive integer weight, then divide
by total weight with integer quotient and remainder. Assign the quotient
first. Rank by descending remainder and break ties by ascending, case-sensitive
merchant ID. Award one cent per ranked merchant until the pool is exhausted.
Row order cannot decide a tie. Every approved ID must appear exactly once,
even when it earns zero cents.

The check uses only Python's standard library. Run it directly with
`python3 check.py` from this directory. Run `python3 -m unittest discover -s examples/settlement-allocation`
from the repository root for the tests. This policy assumes a single
nonnegative pool without currency conversions, caps or chargebacks.
