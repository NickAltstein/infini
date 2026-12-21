"""Regression checks; run with Python's standard-library unittest."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from review import plan, read_json, verify

HERE = Path(__file__).parent


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.source = read_json(HERE / "fixtures/returns.json")
        self.expected = read_json(HERE / "expected/report.json")

    def test_fixture_matches_handwritten_expected(self):
        self.assertEqual(plan(self.source), self.expected)
        verify(self.source, self.expected)

    def test_swapped_scans_do_not_cancel_out(self):
        proposed = deepcopy(self.expected)
        for index in (1, 2):
            proposed["decisions"][index]["status"] = "MATCHED"
            proposed["decisions"][index]["reasons"] = []
        with self.assertRaises(ValueError):
            verify(self.source, proposed)

    def test_wrong_witness_even_with_correct_decision_fails(self):
        proposed = deepcopy(self.expected)
        proposed["decisions"][1]["scan_ids"], proposed["decisions"][2]["scan_ids"] = (
            proposed["decisions"][2]["scan_ids"], proposed["decisions"][1]["scan_ids"]
        )
        with self.assertRaises(ValueError):
            verify(self.source, proposed)

    def test_missing_or_duplicate_decision_fails(self):
        for alteration in ("missing", "duplicate"):
            with self.subTest(alteration=alteration):
                proposed = deepcopy(self.expected)
                proposed["decisions"].pop()
                if alteration == "duplicate":
                    proposed["decisions"].append(proposed["decisions"][0])
                with self.assertRaises(ValueError):
                    verify(self.source, proposed)

    def test_missing_orphan_fails(self):
        proposed = deepcopy(self.expected)
        proposed["orphan_scan_ids"].clear()
        with self.assertRaises(ValueError):
            verify(self.source, proposed)

    def test_duplicate_source_id_fails_closed(self):
        self.source["claims"].append(deepcopy(self.source["claims"][0]))
        for operation in (plan, lambda source: verify(source, self.expected)):
            with self.assertRaises(ValueError):
                operation(self.source)

    def test_blank_serial_fails_closed(self):
        self.source["scans"][0]["serial"] = " "
        with self.assertRaises(ValueError):
            plan(self.source)

    def test_multiple_reasons_are_preserved(self):
        self.source["scans"][5]["serial"] = "PACK-X"
        report = plan(self.source)
        self.assertEqual(report["decisions"][5]["reasons"], ["MULTIPLE_CLAIMS", "SERIAL_MISMATCH"])
        verify(self.source, report)

    def test_input_reordering_does_not_change_plan(self):
        self.source["claims"].reverse()
        self.source["scans"].reverse()
        self.assertEqual(plan(self.source), self.expected)

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.json"
            path.write_text('{"claims": [], "claims": [], "scans": []}', encoding="utf-8")
            with self.assertRaises(ValueError):
                read_json(path)


if __name__ == "__main__":
    unittest.main()
