# Catch a wrong delivery when the truck totals balance

A truck leaves the warehouse with 20 cartons of clips. Two stores expect ten
cartons each. The last stop reports an empty truck, and the receiving desks
report 20 cartons between them. Can the dispatcher close the route?

The [fixture](fixtures/shipment.json) shows why that decision needs one more
check. EAST scanned twelve cartons and WEST scanned eight. A check by route,
or even by route and product, would pass. A receiving clerk needs to know
which stores to call and whether the discrepancy first appears at loading or
at receipt.

## Try the example

From the repository root with the reference CLI installed, use a fresh output
directory for each run. The example needs no network, model key or inventory
system.

```sh
loop=loops/receiving
out=runs/receiving-01
python "$loop/reconcile.py" "$loop/fixtures/shipment.json" "$out"
infini run "$loop/Loopfile.yaml" --mock --work-dir "$out" -o "$out"
infini inspect "$out"
cat "$out/review.json"
```

The Python companion does the actual counting. It validates the input before
creating the directory and refuses to reuse an old one. The reference engine
simulates the agents. Passing `--work-dir` makes it check the three JSON files
on disk. Running the mock by itself only demonstrates the workflow. The
simulated cost and settlement in the trace have no monetary effect.

Compare the report with [expected/review.json](expected/review.json).
The [trace expectation](expected/trace.json) keeps step IDs, actions,
artifacts and check results, leaving timestamps and run IDs out of the
comparison. Run `python -m pytest cli/tests/test_receiving_loop.py -q` with
the development dependencies installed to check both contracts. The test
also corrupts a report in a temporary directory and checks that verification
fails.

## What the receiving desk sees

| Route | Store | SKU | Planned | Loaded | Received | Loading difference | Receiving difference |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| R42 | EAST | CLIP | 10 | 10 | 12 | 0 | +2 |
| R42 | WEST | CLIP | 10 | 10 | 8 | 0 | −2 |

The manifest agrees with the plan at both stops. Start by checking the
delivery records with both stores. A misrouted carton and an incorrect scan
can leave the same evidence. The report leaves that judgment to the clerk.
A verified run can legitimately end with two exceptions awaiting review.

## Why three steps

1. **Identify deliveries.** Each scanner assigns an event ID. Scanner A can
   resend event 2 after a connection drops. Scanner C can also send its own
   event 2 with exactly the same quantity. Keeping one record per scanner
   and event counts the two real receipts of tape once each. Conflicting
   copies of an event stop the batch. The clerk can inspect the source
   export before trying again.
2. **Preserve both handoffs.** Group by route, destination store and SKU.
   A plan has one allocation per group. A truck can carry that allocation
   in several loads, and a store can scan it in several batches. Keep every
   key from all three sources so even an unexpected SKU gets a row. A
   missing quantity contributes zero.
3. **Hand exceptions to a person.** Subtract planned units from loaded
   units, then loaded units from received units. Keep a row if either
   difference is nonzero. A shortage at loading still matters when every
   carton that left the warehouse arrived. Every row retains its three
   counts so a reviewer can check the arithmetic.

## Where the example fits

Use a completed run with a common cutoff across all three exports. Each
quantity must be a positive integer in the same unit. Keep identifiers as
strings and normalize them upstream. Use distinct route IDs for separate
trips and unique event IDs per scanner within the batch. The fixture uses
synthetic identifiers throughout.

Do not use this report to post inventory, infer losses, or reconcile an
open route with scans still arriving. Returns, changed allocations, mixed
units and scanner resets need their own source rules. If an export is
unavailable, wait for it. An empty list means that the source reported
no activity.
