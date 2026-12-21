# Archive volumes

Preflight physical archive box handovers by reconciling inclusive folder spans against each retention series and identifying gaps, overlaps and off-manifest claims even when folder totals agree.

Read [the design and its limits](essay.md). The input under `fixtures/` is synthetic. Run these commands here with the local INFINI CLI, Python 3.11 or newer, PyYAML and pytest installed.

```sh
infini validate Loopfile.yaml
infini run Loopfile.yaml --mock
python3 -m pytest -q test_archive_volumes.py
```

Mock mode exercises the dependency graph. Its retry markers and budget figures are simulated. The reference trace shape is in `expected/trace.json`. The separate offline checker below calculates the business result without model calls or external services.

```python
import json
from pathlib import Path
from archive_volumes import audit

data = json.loads(Path("fixtures/input.json").read_text(encoding="utf-8"))
report = audit(data)
assert report == json.loads(Path("expected/report.json").read_text(encoding="utf-8"))
print(json.dumps(report, indent=2, ensure_ascii=False))
```
