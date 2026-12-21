# Caption delivery review

Check whether a vendor's subtitle timings still match a locked cut. The example
checks the required language list, cue IDs, sequence, overlap and timing drift.
All fixture data is synthetic. No dialogue, source video or credentials are needed.

## Try it

From the repository root with the CLI installed, run the following.

```sh
infini validate loops/caption-delivery/Loopfile.yaml
infini run loops/caption-delivery/Loopfile.yaml --mock
infini conformance tests/conformance/ --mock
python -m unittest discover -s loops/caption-delivery
```

The mock engine simulates the three steps. Its trace should match the shape in
[expected/trace-shape.json](expected/trace-shape.json). Mock verification alone
does not create the reports or decide whether a cut is ready.

To evaluate actual timing data, run the companion check with Python 3.11+.
It uses only the standard library. Supply a **new** directory for the result.

```sh
python loops/caption-delivery/check_delivery.py loops/caption-delivery/fixtures/delivery.json runs/harbor-r7
```

**Expect exit 1 for this fixture.** The Spanish track is within tolerance.
French cue B starts 20 ms before A ends and ends 180 ms late. Cue C is missing.
The Italian track is absent. The tool writes three reports, reproduced together
in [expected/review.json](expected/review.json).

| File | Decision it supports |
| --- | --- |
| inventory.json | Did all requested tracks arrive for this cut? |
| exceptions.json | Which track, cue and boundary needs attention? |
| decision.json | Should the coordinator hold the delivery? |

Exit 0 means all timing checks passed. Exit 1 means hold for correction.
Exit 2 indicates an input or output error. Never release on an error or partial report.
To try a clear result, replace the French cues with a copy of the master,
add an Italian copy and run again with a fresh output directory.

## Input contract

Use [fixtures/delivery.json](fixtures/delivery.json) as a template. Supply a
cut label, a nonnegative integer tolerance in milliseconds, distinct required
track names, an ordered master list and an object mapping track names to
cue lists. A row is `[stable_id, start_ms, end_ms]`. Preserve identifiers from
the master across languages. Reject source files without reliable IDs before
building a manifest. Never infer IDs from refreshed row numbers after edits.

The sample policy permits offsets of exactly 80 ms in either direction and
allows adjacent cues to touch. Adjust the tolerance to the delivery agreement.
A split, merge, unexpected track or ambiguous join requires review.
The checker does not inspect language, verify cut identity against media,
or publish anything. See [the design notes](essay.md) for scope and tradeoffs.
