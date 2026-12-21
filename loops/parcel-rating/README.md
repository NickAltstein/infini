# Parcel rating

Check the base charge for multi-carton shipments before approving a carrier invoice. This example makes a common billing decision explicit. At what point must the carrier round the weights?

In the [synthetic batch](fixtures/invoice.json), the comparable totals agree exactly. A reviewer still needs to investigate three discrepancies and three incomplete records.

| Shipment | Contract | Invoice | Review |
| --- | ---: | ---: | --- |
| MIX | $7.50 | $5.00 | Pooling physical and volume weights before comparison fits |
| ROUND | $5.00 | $3.75 | Two alternative rules fit |
| EXTRA | $2.50 | $6.25 | Neither alternative fits |
| MATCH | $1.25 | $1.25 | Exact match |
| TWICE, UNKNOWN, WAIT | — | — | Duplicate charge, missing manifest, missing charge |

## Run the calculator

From this directory, with Python 3.11 or newer, run the following commands. The calculator uses only the standard library. It needs no account or network connection.

```sh
python3 audit.py fixtures/invoice.json
python3 audit.py fixtures/invoice.json --check expected
python3 -m unittest discover -s . -p test_audit.py
```

Use `--out NEW_DIRECTORY` to write the grouped inputs, billable units and review as separate JSON files. The directory must be new. For a batch gate, add `--fail-on-review`. It returns 1 if anything is disputed or held. A successful calculation normally returns 0, including when it finds discrepancies. Invalid input or a failed comparison returns 2.

## Run the INFINI workflow

With the project CLI installed, run from the repository root.

```sh
d=loops/parcel-rating
infini validate "$d/Loopfile.yaml"
infini run "$d/Loopfile.yaml" --mock --work-dir "$d" --output runs/parcel-rating
python3 "$d/check_trace.py" runs/parcel-rating/run.json
infini conformance tests/conformance/ --engine infini --mock
```

INFINI simulates the three agent steps. The working directory enables two real verification commands. They recompute the fixture, compare every artifact and run the tests. The trace checker checks step order, output names and evidence that both commands ran. It rejects a simulation with skipped commands. A verified trace means the review accurately reflects the fixture. It gives no permission to pay an invoice.

## Change the inputs

Supply a separate JSON document following the fixture. A batch has one USD tariff. Specify the dimensional divisor in cubic centimetres per kilogram, the billing step in grams, and the base price in cents per step. Cartons have integer grams and three positive integer dimensions in centimetres. Use one nonnegative integer charge per shipment in cents. Identifiers accept letters, digits, dots, hyphens and underscores, start with a letter or digit and have a 64-character limit.

The [design notes](essay.md) explain the arithmetic and where to draw the review boundary.
