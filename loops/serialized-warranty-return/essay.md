# Serialized warranty return review

## The problem: aggregate counts can hide compensating errors

A vehicle service network replaces individually serialized parts. Before a
warranty reviewer can consider reimbursement, the defective part is supposed
to be returned to a depot and its identifier recorded against the service
claim. A depot export and claim export both look balanced at the end of the
week: two expected parts returned, two parts scanned. But the depot has
associated part B with claim C03 and part C with C02. A review based only on
the number of parts would miss both errors. Even a report containing the two
correct serials would not be sufficient if it failed to preserve the
association between each serial and each claim.

The same problem appears when a missing return is hidden by a duplicate scan,
or when two claims both refer to a single serialized return. The relevant
unit of review is the identity and provenance of each claim, not a total.
This small loop demonstrates that distinction with synthetic identifiers
representing battery packs. It is a read-only review aid, not a warranty
policy, a safety decision, or an accounting system.

## Inputs and disposition

The fixture contains two lists from distinct sources. Each claim has a
unique claim ID and the serial of the part expected at the depot. Each scan
has a unique scan ID, the associated claim ID and the actually scanned
serial. IDs are opaque, case-sensitive, nonempty strings; comparison is exact.
There is no attempt to infer a missing serial, correct a typo, or reconcile
different numbering schemes. Such transformations require separately
agreed master-data rules. Invalid schemas, duplicate record IDs and ambiguous
JSON keys reject the input instead of silently discarding evidence.

The planner groups scans by claim ID and counts claims by serial. It emits
one decision for every claim, with the original serial, the IDs of all
associated scans, and the complete set of applicable reasons:

- MISSING_SCAN: no scan references the claim.
- MULTIPLE_SCANS: more than one scan references the claim, even if all
  serials agree. A reviewer can determine whether it is a rescan.
- SERIAL_MISMATCH: at least one associated scan differs from the expected
  serial.
- MULTIPLE_CLAIMS: the expected serial appears in more than one claim.

A decision is HOLD if any reason applies; otherwise it is MATCHED.
MATCHED means only that the selected data passes these limited identity
checks. It does not establish eligibility, physical condition, authenticity,
whether a part can be repaired, or whether any money should move. Orphan
scans are reported separately, because they have no known claim to which a
decision can be attached.

## Separate planning from acceptance

The Loopfile describes a producer step followed by deterministic syntactic
verification. The offline checker does not invoke the planner. Instead, it
reconstructs each decision from the input rows by looking up the claim,
finding all its scans, and checking the required reasons individually. It
rejects incomplete coverage, duplicate or unknown decisions, mismatched
serials, invented or omitted witnesses, wrong reasons, wrong dispositions,
and missing orphan scans. Reordering complete decision lists is harmless.

This separation is valuable when an agent writes a fluent, well-formed report:
JSON validity and the correct number of rows say nothing about the truth of
the report. In the fixture, the two swapped scans must both be held and must
identify the correct scan IDs. Two claims reference another single serial;
both must be held, not just the last one seen. An orphan must remain visible
even though it is absent from the claim export. The handwritten expected
report provides a small known result and tests deliberately corrupt the report
while keeping its shape valid.

## Run the example

From the repository root, on Python 3.11 or newer:

```sh
python loops/serialized-warranty-return/review.py plan \
  loops/serialized-warranty-return/fixtures/returns.json warranty-return-report.json
python loops/serialized-warranty-return/review.py verify \
  loops/serialized-warranty-return/fixtures/returns.json warranty-return-report.json
python -m unittest discover -s loops/serialized-warranty-return -p 'test_*.py'
infini validate loops/serialized-warranty-return/Loopfile.yaml
```

The scripts use only the standard library. Supply a fresh output filename;
the planner will not overwrite an existing file. The expected example has
seven claim decisions (one MATCHED and six HOLD) and one orphan scan. The
Loopfile can also be exercised with `infini run ... --mock`, but that mode
simulates steps and checks; it does not execute the offline planner or establish
that a real report was created. Run the explicit commands above for actual
evidence verification. A live runtime requires an integration that supplies
the fixture and executes the declared deterministic checker from the
repository root. This contribution does not add that integration.

## When not to use this pattern

Do not treat a serial match as documentary proof that a part arrived or that
a claim is eligible. In practice, depots may scan entries repeatedly, serials
may only be unique within a manufacturer or product type, and records may
arrive late. Before deploying this example, agree on the identifier namespace,
export windows, handling of legitimate rescans, authorized corrections, and
privacy controls. Real reports should use redacted data where possible and
retain evidence in an approved system. Keep review routing separate from
payment and inventory mutations. The checker uses straightforward row scans
for auditability; for production-sized exports, benchmark and improve its
performance before deployment.

The reusable design pattern is to make each decision carry source witnesses
and to verify those witnesses against the original data, rather than trusting
aggregated counts or a model's confidence score.
