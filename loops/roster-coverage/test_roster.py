"""Run with python -m unittest discover -s loops/roster-coverage."""
import json
import unittest
from copy import deepcopy
from pathlib import Path

from roster import audit, instant

ROOT = Path(__file__).parent


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class RosterTest(unittest.TestCase):
    def setUp(self):
        self.data = read("fixtures/repaired.json")
        self.shifts = self.data["shifts"]

    def test_overnight_and_relief(self):
        for case in ("shortfall", "repaired"):
            snapshot = read(f"fixtures/{case}.json")
            original = deepcopy(snapshot)
            self.assertEqual(audit(snapshot), read(f"expected/{case}.json"))
            self.assertEqual(snapshot, original)
            snapshot["requirements"].reverse()
            snapshot["shifts"].reverse()
            self.assertEqual(audit(snapshot), read(f"expected/{case}.json"))

    def test_one_minute_gap(self):
        self.shifts[1]["start"] = "2026-12-21T16:01Z"
        gap, = audit(self.data)["intervals"]
        self.assertEqual((gap["start"], gap["end"]), ("2026-12-21T16:00Z", "2026-12-21T16:01Z"))
        self.assertEqual(gap["findings"]["gaps"][0]["desk"], "chat")

    def test_same_person_twice_cannot_cover_two_slots(self):
        self.data["requirements"][0]["min"] = 2
        self.shifts.append(dict(self.shifts[0], id="c3"))
        first = audit(self.data)["intervals"][0]["findings"]
        self.assertEqual(first["gaps"], [{"desk": "chat", "min": 2, "present": ["alex"], "short": 1}])

    def test_unrelated_handoff_does_not_split_gap(self):
        del self.shifts[:2]
        gap, = audit(self.data)["intervals"]
        self.assertEqual(gap["start"], "2026-12-21T15:00Z")
        self.assertEqual(gap["end"], "2026-12-21T17:00Z")

    def test_handoff_with_no_shifts(self):
        self.shifts.clear()
        gap, = audit(self.data)["intervals"]
        self.assertEqual(len(gap["findings"]["gaps"]), 2)

    def test_same_clock_reading_different_instants(self):
        delta = instant("2026-11-01T01:15-05:00") - instant("2026-11-01T01:15-04:00")
        self.assertEqual(delta.total_seconds(), 3600)

    def test_invalid_inputs_do_not_report_success(self):
        for field, value in [("start", "2026-12-21T23:00"), ("end", self.shifts[0]["start"]),
                             ("id", "p2"), ("person", " "), ("desk", "phoen"),
                             ("start", "2026-12-21T11:01+09:67")]:
            copy = deepcopy(self.data)
            copy["shifts"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit(copy)

    def test_ambiguous_requirements(self):
        for invalid in (False, True, 0, 1.25):
            copy = deepcopy(self.data)
            copy["requirements"][0]["min"] = invalid
            with self.assertRaises(ValueError):
                audit(copy)
        self.data["requirements"].append(self.data["requirements"][0])
        with self.assertRaises(ValueError):
            audit(self.data)


if __name__ == "__main__":
    unittest.main()

