import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from check import load, reconcile


class SettlementTest(unittest.TestCase):
    def setUp(self):
        self.batch = {"total_cents": 10000, "weights": {"c": 1, "a": 1, "b": 1}}

    def test_ties_use_id_even_when_input_order_changes(self):
        reconcile(self.batch, {"b": 3333, "a": 3334, "c": 3333})

    def test_wrong_recipient_despite_matching_total(self):
        with self.assertRaisesRegex(
            ValueError, "a: expected 3334, got 3333; c: expected 3333, got 3334"
        ):
            reconcile(self.batch, {"a": 3333, "b": 3333, "c": 3334})

    def test_weight_precedes_tie_break_and_zero_is_explicit(self):
        reconcile({"total_cents": 1, "weights": {"a": 1, "b": 3}}, {"a": 0, "b": 1})

    def test_exact_above_float_precision(self):
        reconcile(
            {"total_cents": 2**54 + 1, "weights": {"z": 1, "a": 1}},
            {"z": 2**53, "a": 2**53 + 1},
        )

    def test_reject_invalid_inputs(self):
        for draft in (
            {"a": 10000},
            {"a": 3334, "b": 3333, "x": 3333},
            {"a": 3334.0, "b": 3333, "c": 3333},
        ):
            with self.subTest(draft=draft), self.assertRaises(ValueError):
                reconcile(self.batch, draft)
        for value in (True, 0, -1, 1.5):
            with self.subTest(weight=value), self.assertRaises(ValueError):
                reconcile({"total_cents": 1, "weights": {"a": value}}, {"a": 1})

    def test_duplicate_keys_are_rejected_before_json_collapses_them(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "draft.json"
            path.write_text('{"a": 99, "a": 100}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load(path)
