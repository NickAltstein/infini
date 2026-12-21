# Press capacity

Audit a manufacturing promise against shift windows, merged maintenance and a single setup, then report attainable whole units, lost minutes and the remaining shortfall.

Read [the design and its limits](essay.md). The input under `fixtures/` is synthetic. Run these commands here with the local INFINI CLI, Python 3.11 or newer, PyYAML and pytest installed.

```sh
infini validate Loopfile.yaml
infini run Loopfile.yaml --mock
python3 -m pytest -q test_press_capacity.py
```

Mock mode exercises the dependency graph. Its retry markers and budget figures are simulated. The reference trace shape is in `expected/trace.json`. The separate offline checker below calculates the business result without model calls or external services.

```python
import json
from pathlib import Path
from press_capacity import audit

data = json.loads(Path("fixtures/input.json").read_text(encoding="utf-8"))
report = audit(data)
assert report == json.loads(Path("expected/report.json").read_text(encoding="utf-8"))
print(json.dumps(report, indent=2, ensure_ascii=False))
```
