# Meter rollover

Reconcile facility water meter readings with documented zero resets and physical flow ceilings, reporting uniquely determined volumes separately from impossible jumps and unknowable totals.

Read [the design and its limits](essay.md). The input under `fixtures/` is synthetic. Run these commands here with the local INFINI CLI, Python 3.11 or newer, PyYAML and pytest installed.

```sh
infini validate Loopfile.yaml
infini run Loopfile.yaml --mock
python3 -m pytest -q test_meter_rollover.py
```

Mock mode exercises the dependency graph. Its retry markers and budget figures are simulated. The reference trace shape is in `expected/trace.json`. The separate offline checker below calculates the business result without model calls or external services.

```python
import json
from pathlib import Path
from meter_rollover import audit

data = json.loads(Path("fixtures/input.json").read_text(encoding="utf-8"))
report = audit(data)
assert report == json.loads(Path("expected/report.json").read_text(encoding="utf-8"))
print(json.dumps(report, indent=2, ensure_ascii=False))
```
