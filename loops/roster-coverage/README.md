# Roster coverage

Audit a support rota twice, before and after moving a handoff. The gap in the first snapshot runs from 16:00 to 16:15 UTC. Alex is booked on both chat and phone. The second snapshot moves the chat handoff 15 minutes earlier.

From the repository root with Python 3.11+ and the project CLI installed, run

```sh
python loops/roster-coverage/roster.py loops/roster-coverage/fixtures/shortfall.json
python loops/roster-coverage/roster.py loops/roster-coverage/fixtures/repaired.json
python -m unittest discover -s loops/roster-coverage
infini validate loops/roster-coverage/Loopfile.yaml
python loops/roster-coverage/verify_trace.py
infini conformance tests/conformance/ --engine infini --mock
```

Only the last three commands need the project CLI. The trace check uses the reference engine in mock mode with a real working directory. The three checks execute locally using Python on PATH. Without a working directory the reference mock simulates verification. No live model, live shift data or external scheduling system is needed.

## Audit a different snapshot

Copy one fixture. Replace its two arrays with complete records. Use a single JSON object encoded in UTF-8.

| Array | Fields per record |
| --- | --- |
| requirements | desk, start, end, min (positive integer) |
| shifts | id (unique shift), person (stable alias), desk, start, end |

Use case-sensitive text IDs and minute precision with an explicit UTC offset, e.g. `2026-12-22T00:00+08:00`. Requirements on a desk must never overlap. Use half-open intervals. A conflicting worker counts at neither desk until the conflict is resolved. Conflicts are flagged across all submitted shifts, including time outside a minimum staffing window. The report lists gaps only during required coverage.

Run `python roster.py snapshot.json` from this directory. Read the JSON decision and intervals on stdout. Both a review finding and a covered roster are valid audit results. Invalid input or a mismatch with an optional `--expect expected.json` exits with status 2. The included Loopfile checks the two fixed fixtures. Auditing a new snapshot does not automatically add it to the regression suite.

