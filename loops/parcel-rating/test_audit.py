"""Offline, standard-library checks. Run with unittest discovery in this directory."""
import json
import math
import random
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from audit import audit, read

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "fixtures/invoice.json"


def run_cli(*args):
    return subprocess.run([sys.executable, str(HERE / "audit.py"), *args],
                          capture_output=True, text=True, timeout=10)


class ParcelTests(unittest.TestCase):
    def setUp(self):
        self.invoice = read(SOURCE)

    def test_golden_files_and_non_cancelling_summary(self):
        output = audit(self.invoice)
        for filename, obj in output.items():
            self.assertEqual(obj, read(HERE / "expected" / filename))
        self.assertEqual(output["review.json"]["summary"], {
            "currency": "USD", "matched": 1, "disputed": 3, "held": 3,
            "over_cents": 375, "under_cents": 375, "net_cents": 0, "review_required": True,
        })

    def test_ambiguous_and_unexplained_charges(self):
        rows = audit(self.invoice)["review.json"]["shipments"]
        self.assertEqual(rows["MIX"]["also_fits"], ["pool_first"])
        self.assertEqual(rows["ROUND"]["also_fits"], ["round_once", "pool_first"])
        self.assertEqual(rows["EXTRA"]["also_fits"], [])
        self.assertEqual(rows["MATCH"]["status"], "match")

    def test_incomplete_evidence_never_gets_a_delta(self):
        rows = audit(self.invoice)["review.json"]["shipments"]
        for sid, reason in [("WAIT", "no_charge"), ("TWICE", "multiple_charges"),
                            ("UNKNOWN", "no_manifest")]:
            self.assertEqual(rows[sid], {"status": "hold", "reasons": [reason]})

    def test_zero_is_a_charge(self):
        self.invoice["lines"][0]["cents"] = 0
        result = audit(self.invoice)["review.json"]["shipments"]["MIX"]
        self.assertEqual(result["delta_cents"], -750)

    def test_permutation_and_axis_rotation(self):
        original = audit(self.invoice)
        self.invoice["cartons"].reverse()
        self.invoice["lines"].reverse()
        for carton in self.invoice["cartons"]:
            carton["cm"].reverse()
        self.assertEqual(audit(self.invoice), original)

    def test_fractional_gram_crosses_a_step(self):
        box = self.invoice["cartons"][0]
        box.update(grams=1, cm=[1, 1, 2501])
        steps = audit(self.invoice)["weights.json"]["MIX"]["cartons"]["A"]
        self.assertEqual(steps, {"steps": 2, "basis": "volume"})

    def test_rational_oracle(self):
        rng = random.Random(837)
        for _ in range(500):
            divisor = rng.randint(3001, 8001)
            step = rng.randint(1, 1000)
            self.invoice["tariff"].update(cm3_per_kg=divisor, step_g=step)
            rows = self.invoice["cartons"][:2]
            actual, volume = [], []
            for row in rows:
                row.update(grams=rng.randint(1, 9000), cm=[rng.randint(1, 40) for _ in range(3)])
                actual.append(Fraction(row["grams"], step))
                volume.append(Fraction(math.prod(row["cm"]) * 1000, divisor * step))
            maxima = list(map(max, actual, volume))
            weight = audit(self.invoice)["weights.json"]["MIX"]
            self.assertEqual(weight["contract_steps"], sum(map(math.ceil, maxima)))
            self.assertEqual(weight["round_once_steps"], math.ceil(sum(maxima)))
            self.assertEqual(weight["pool_first_steps"], math.ceil(max(sum(actual), sum(volume))))

    def test_bad_input_fails_closed(self):
        for field, value in [("grams", True), ("cm", [1, 2]), ("cm", [5, 2, 0]),
                             ("grams", 0.4), ("shipment", ""), ("shipment", " MIX")]:
            bad = read(SOURCE)
            bad["cartons"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                audit(bad)
        self.invoice["cartons"].append(self.invoice["cartons"][0])
        with self.assertRaisesRegex(ValueError, "duplicate carton"):
            audit(self.invoice)

    def test_invalid_tariff_or_money_is_rejected(self):
        for field, value in [("currency", "EUR"), ("step_g", 0), ("cm3_per_kg", -1),
                             ("cents_per_step", 2.1), ("cents", -1), ("cents", False)]:
            bad = read(SOURCE)
            target = bad["lines"][0] if field == "cents" else bad["tariff"]
            target[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit(bad)

    def test_command_line_strict_mode(self):
        self.assertEqual(run_cli(SOURCE, "--fail-on-review").returncode, 1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "clean.json"
            self.invoice["cartons"] = [self.invoice["cartons"][4]]
            self.invoice["lines"] = [self.invoice["lines"][2]]
            path.write_text(json.dumps(self.invoice), encoding="utf-8")
            self.assertEqual(run_cli(path, "--fail-on-review").returncode, 0)
            path.write_text('{"x": 1, "x": 2}', encoding="utf-8")
            self.assertIn("duplicate JSON key", run_cli(path).stderr)

    def test_no_overwrite_and_drift_detection(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "evidence"
            self.assertEqual(run_cli(SOURCE, "--out", output).returncode, 0)
            self.assertEqual(run_cli(SOURCE, "--out", output).returncode, 2)
            self.assertEqual(run_cli(SOURCE, "--check", output).returncode, 0)
            (output / "review.json").write_text("{}", encoding="utf-8")
            run = run_cli(SOURCE, "--check", output)
            self.assertEqual(run.returncode, 2)
            self.assertIn("mismatch in review.json", run.stderr)


if __name__ == "__main__":
    unittest.main()
