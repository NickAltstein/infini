"""Run a Loopfile on LangGraph (mock), then replay it from step s2."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph_adapter import LangGraphAdapter

from infini.replay import replay

LOOPFILE = """\
LOOPFILE: "1.0"
name: replay-example
version: 1.0.0
OBJECTIVE: "Replay example."
AGENTS:
  - { name: builder, role: builder, model_tier: sonnet }
STEPS:
  - { id: s1, name: step1, action: do_thing, uses: builder, produces: [out.txt] }
  - { id: s2, name: step2, action: verify, uses: builder, depends_on: [s1] }
VERIFY:
  syntactic: ["out.txt:exists"]
  semantic: ["judge:quality>=80"]
  confidence_threshold: 80
BUDGET: { dollars: 5, minutes: 10 }
STOP_WHEN: ["all_verify_passed"]
"""

with tempfile.TemporaryDirectory() as tmp:
    adapter = LangGraphAdapter()
    source = Path(tmp) / "source"
    run = adapter.run(adapter.parse(LOOPFILE), mock=True, output_dir=source, verbose=False)
    for frozen in (False, True):
        result = replay(source, from_step="s2", freeze_model_calls=frozen,
                        output_dir=Path(tmp) / str(frozen), verbose=False)
        print(f"frozen={frozen}", result.engine["type"], result.loopfile_hash == run.loopfile_hash)
