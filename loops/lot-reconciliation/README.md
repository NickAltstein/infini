# Lot reconciliation

From this directory with Python 3.11 or newer, run:

    python reconcile.py fixtures/example.json
    python -m unittest discover -v

The first command writes one JSON object to stdout. Compare it with expected/example.json. Invalid input raises ValueError. No network, account or model required.

For an isolated mock conformance run from the repository root with the INFINI CLI installed:

    mkdir -p runs/lot-suite/lot-reconciliation
    cp loops/lot-reconciliation/{Loopfile.yaml,expected.json} runs/lot-suite/lot-reconciliation/
    infini conformance runs/lot-suite --mock

The CLI reads expected.json beside the manifest. The mock checks orchestration only. The Python reference implements the three actions locally, without registering a live engine plugin. The manifest budget is for simulation. Never send real warehouse data to a model.

Input rows are exact, case-sensitive strings followed by a nonnegative integer where applicable. Scope uses [sku, lot]. Stock and holds use [site, sku, lot, units]. Supply one aggregate row per key from a common cutoff in the same unit. Report columns are site, sku, lot, stock, held, status. Null means missing. Coverage lists in-scope pairs absent from stock independently of row exceptions. Any finding requires manual investigation. See essay.md for limitations.
