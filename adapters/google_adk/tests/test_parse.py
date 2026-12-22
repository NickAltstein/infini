"""The parse contract must work with an ordinary infini-cli install."""

from pathlib import Path

import pytest
import yaml
from infini.parse import Loopfile

from adapters.google_adk import ADAPTER, ValidationError

HERE = Path(__file__).resolve().parents[1]
EXAMPLE = HERE / "examples/captions.yaml"


@pytest.mark.parametrize("collection", ["corpus", "conformance"])
def test_reference_documents(collection):
    files = sorted((HERE.parents[1] / "tests" / collection).glob("*/Loopfile.yaml"))
    assert files
    for path in files:
        text = path.read_text()
        parsed = ADAPTER().parse(text)
        assert isinstance(parsed, Loopfile)
        source = yaml.safe_load(text)
        assert list(parsed.raw) == list(source)
        assert [s.id for s in parsed.steps] == [s["id"] for s in source["STEPS"]]


def test_nested_schema_error_has_path():
    text = EXAMPLE.read_text().replace("role: verifier", "role: unknown")
    with pytest.raises(ValidationError) as info:
        ADAPTER().parse(text)
    assert info.value.errors[0]["path"] == ["AGENTS", 1, "role"]


@pytest.mark.parametrize("text", ["", "bad: [", "- a", "LOOPFILE: '2.0'"])
def test_malformed_inputs_have_locations(text):
    with pytest.raises(ValidationError) as info:
        ADAPTER().parse(text)
    assert info.value.errors
    assert all("path" in e and e["message"] for e in info.value.errors)


def test_generated_matrix_declares_only_validation():
    from ci.generate_matrix import generate_matrix

    matrix = generate_matrix().splitlines()
    (row,) = [line for line in matrix if line.startswith("| google_adk |")]
    cells = [value.strip() for value in row.strip("|").split("|")]
    assert cells[3] == "✅"
    assert cells.count("✅") == 1
