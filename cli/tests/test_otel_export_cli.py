"""Test CLI OpenTelemetry-style trace export (`infini run --otel`)."""
from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from infini.cli import cli


def test_cli_run_otel_exports_valid_genai_spans(tmp_path):
    """`infini run --mock --otel` writes valid JSON with experimental gen_ai.* attributes."""
    repo_root = Path(__file__).resolve().parents[2]
    quickstart = repo_root / "examples" / "quickstart.yaml"
    out_dir = tmp_path / "otel-out"

    runner = CliRunner()
    result = runner.invoke(cli, ["run", str(quickstart), "--mock", "--otel", "-o", str(out_dir)])
    assert result.exit_code == 0, result.output

    otel_path = out_dir / "otel-trace.json"
    assert otel_path.is_file()
    data = json.loads(otel_path.read_text(encoding="utf-8"))

    assert "resourceSpans" in data
    spans = data["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(spans) >= 1
    attr_keys = {a["key"] for a in spans[0].get("attributes", [])}
    assert any(k.startswith("gen_ai.") for k in attr_keys)
    assert "gen_ai.system" in attr_keys
    assert "gen_ai.workflow.name" in attr_keys
