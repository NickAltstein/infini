# Which shipments used the misprinted label?

A packaging supplier flags one roll of labels. Two lines cut the roll into
smaller lots. One line packs a kit with an unrelated carton, and a warehouse
later bundles kits from both lines. A planner needs the shipment IDs to
review before the next dispatch. Searching for the roll number on shipping
records misses every kit. Adding up units along each route counts the
bundles twice. Flagging everything that shares a carton supplier sweeps in
another product line.

Lot trace prepares a read-only review queue for that decision. It works
when each destination lot has a recorded list of direct inputs and the
presence of any flagged input is enough to trigger review. The fixture is
fictional. The loop can check a proposed queue against a snapshot. Only
the operator can decide whether the snapshot covers the relevant sites
and dates or whether any shipment should be held.

## Run the example

From the repository root with the CLI installed, use a fresh directory
for each snapshot. The commands below use a POSIX shell and Python 3.

```sh
case_dir=$(mktemp -d) &&
  cp loops/lot-trace/lots.py loops/lot-trace/fixtures/snapshot.json "$case_dir/" &&
  (cd "$case_dir" && python3 lots.py prepare) &&
  infini run loops/lot-trace/Loopfile.yaml --mock --work-dir "$case_dir" --output "$case_dir/run" &&
  cat "$case_dir/review.json"
```

The reference engine simulates the agent steps. The local Python program
does the actual preparation. Passing `--work-dir` makes VERIFY read both
files and execute the checker in that directory. Keep the supplied
`lots.py` there and only use trusted code. Only the reference engine with both
`--mock` and `--work-dir` performs these checks in this CLI version.
A plain mock run or a `--live` result can say verified without running
the audit. The checker reads the existing proposal
without regenerating it, so you can also test a queue from another planner.

Expect S1, S2 and S4, a total of 22 units. In `scope.json`, follow
`bundle` to `kit-a` to `label-17`. The other route through `kit-b`
also works. S3 shares the destination and quantity of S2 but only contains
material from the unflagged branch. Replace S2 with S3 from the source
snapshot in `review.json` and repeat just the engine command. The run
must end unverified even though both JSON files still parse and every
destination total balances. See `expected/trace.json` for the successful
trace projection and `cli/tests/test_lot_trace.py` for both outcomes.

## Why keep a witness?

A planner walks forward from the flagged lot and remembers the first
parent that led to each new lot. The auditor has a different job. It
checks that every listed lot except the root cites a real input which
is itself in scope. The input graph must be acyclic, so following those
pointers can only terminate at the flagged lot. This excludes unrelated
branches. The auditor then examines every input edge for a missing child
of an affected parent. This catches omissions even when the missing lot
has no shipment yet. Each shipment ID must occur exactly when its lot is
in scope, with its original destination, lot and positive whole unit count.

## Boundaries

Use unique, case-sensitive IDs across the entire export. Each shipment
record represents one line with one lot. Assign distinct line IDs before
processing split orders. List every source lot explicitly with an empty
parent list. An unknown parent or a cycle makes the snapshot unsuitable
for this check. An empty queue is a valid result if no affected lot shipped.

This model cannot infer missing transformations, resolve recycled lot IDs,
or apportion blended quantities. Use a quantity-aware inventory ledger
for those questions. If the input changes, keep the original snapshot
and its trace together and start a new review. Nothing in this example
writes to a warehouse system or sends a message to a recipient.
