import json
import unittest
from pathlib import Path

from reconcile import run, validate, verify

ROOT = Path(__file__).parent


class TestLots(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "fixtures/example.json").read_text())

    def test_offset_and_unrelated_sku(self):
        expected = json.loads((ROOT / "expected/example.json").read_text())
        self.assertEqual(run(self.data), expected)

    def test_permutation(self):
        first = run(self.data)
        for rows in self.data.values():
            rows.reverse()
        self.assertEqual(first, run(self.data))

    def test_missing_not_zero(self):
        self.data["holds"] = [["East","A","007",0], ["North","A","007",1]]
        self.assertEqual([r[-1] for r in run(self.data)["report"]],
                         ["short", "missing_stock", "missing_hold"])

    def test_balanced(self):
        self.data["holds"] = self.data["stock"]
        self.assertEqual(run(self.data)["coverage"]["exceptions"], 0)

    def test_duplicate(self):
        for field in self.data:
            with self.subTest(field=field), self.assertRaises(ValueError):
                run({**self.data, field: self.data[field] * 2})

    def test_invalid_units(self):
        for value in (-1, True, 3.2, "3", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.data["stock"][0][-1] = value
                run(self.data)

    def test_empty_scope(self):
        with self.assertRaises(ValueError):
            run({**self.data, "scope": []})

    def test_partial_report(self):
        with self.assertRaises(ValueError):
            verify(*validate(self.data), run(self.data)["report"][:1])

    def test_leading_zero(self):
        self.data["scope"] = [["A","7"]]
        self.assertEqual(run(self.data)["coverage"]["absent_from_stock"], [["A","7"]])
