import json
from pathlib import Path
import unittest

from check_delivery import assess, unique_keys

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.example = read("fixtures/delivery.json")
        self.sample = {**self.example, "required": ["es"],
                       "tracks": {"es": self.example["tracks"]["es"]}}
        self.rows = self.sample["tracks"]["es"]

    def issues(self):
        return assess(self.sample)["exceptions"]["es"]

    def test_reference_decision(self):
        self.assertEqual(assess(self.example), read("expected/review.json"))

    def test_inclusive_limit(self):
        self.assertEqual(assess(self.sample)["decision"]["batch"], "clear")
        self.rows[1][2] += 1
        self.assertEqual(self.issues()[0]["end_delta_ms"], 81)

    def test_negative_offset(self):
        self.rows[0][1] = 719
        self.assertEqual(self.issues()[0]["start_delta_ms"], -81)

    def test_timing_only_overlap(self):
        self.rows[0][2] = 2450
        self.assertEqual(assess(self.sample)["exceptions"], {})
        self.rows[0][2] += 1
        self.assertEqual(self.issues(), [
            {"reason": "overlap", "id": "B", "with": "A", "overlap_ms": 1}])

    def test_nested_overlap(self):
        self.rows[0][2] = 7500
        conflicts = [i["id"] for i in self.issues() if i["reason"] == "overlap"]
        self.assertEqual(conflicts, ["B", "C"])

    def test_missing_id_does_not_shift_remaining_rows(self):
        self.rows.pop(1)
        self.assertEqual(self.issues(), [{"reason": "missing_cue", "id": "B"}])

    def test_reordered_and_extra_cues(self):
        self.rows.reverse()
        self.rows.append(["D", 7000, 7500])
        self.assertEqual([item["reason"] for item in self.issues()],
                         ["changed_order", "unexpected_cue"])

    def test_bad_row_blocks_delivery(self):
        for extra in (["A", 1, 2], ["D", True, 2], ["D", 1, 1], [], "bad"):
            with self.subTest(extra=extra):
                self.rows.append(extra)
                self.assertEqual(self.issues()[0]["reason"], "invalid_track")
                self.rows.pop()

    def test_unexpected_track(self):
        self.sample["tracks"]["ar"] = self.rows
        result = assess(self.sample)
        self.assertEqual(result["inventory"]["unexpected"], ["ar"])
        self.assertEqual(result["decision"]["batch"], "hold")

    def test_bad_input_rejected(self):
        for changes in ({"master": []}, {"master": [["A", 0, 4], ["B", 3, 5]]},
                        {"tolerance_ms": -1}, {"tolerance_ms": True},
                        {"required": ["es", "es"]}, {"required": []}, {"tracks": []}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                assess({**self.example, **changes})
        with self.assertRaises(ValueError):
            json.loads('{"en": [], "en": []}', object_pairs_hook=unique_keys)


if __name__ == "__main__":
    unittest.main()
