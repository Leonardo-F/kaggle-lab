"""Synthetic tests for the archive-time per-puzzle best selector."""

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

SANTA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANTA / "src"))
from best_of_submissions import best_of
from verify import verify

PUZZLE_HEADER = ("id", "starting_values", "targets", "value_limit", "registers")
PUZZLES = (
    ("p1", "[12,5]", "[7]", 30, 4),
    ("p2", "[3,4]", "[1]", 30, 4),
    ("p3", "[2,3]", "[6]", 30, 4),
)
SHORT = {
    "p1": [["-", 0, 1, 2]],
    "p2": [["-", 1, 0, 2]],
    "p3": [["*", 0, 1, 2]],
}
LONG = {
    "p1": [["-", 0, 1, 2], ["+", 2, 1, 2]],
    "p2": [["-", 1, 0, 2], ["+", 2, 0, 2]],
    "p3": [["*", 0, 1, 2], ["*", 2, 1, 2]],
}
ALT_LONG = {
    "p1": [["-", 0, 1, 2], ["+", 2, 0, 2]],
    "p2": [["-", 1, 0, 2], ["+", 2, 1, 2]],
    "p3": [["*", 0, 1, 2], ["*", 2, 0, 2]],
}


def encode(program):
    return json.dumps(program, separators=(",", ":"))


class BestOfSubmissionsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.puzzles = self.root / "puzzles.csv"
        self.first = self.root / "first.csv"
        self.second = self.root / "second.csv"
        self.output = self.root / "best.csv"
        with self.puzzles.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(PUZZLE_HEADER)
            writer.writerows(PUZZLES)

    def write_submission(self, path, programs):
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(("id", "program"))
            for pid in ("p1", "p2", "p3"):
                writer.writerow((pid, encode(programs[pid])))

    def rows(self):
        with self.output.open(newline="", encoding="utf-8") as stream:
            return [(row["id"], json.loads(row["program"]))
                    for row in csv.DictReader(stream)]

    def test_takes_each_puzzle_minimum_and_last_input_wins_ties(self):
        self.write_submission(self.first, {"p1": LONG["p1"], "p2": SHORT["p2"],
                                           "p3": ALT_LONG["p3"]})
        self.write_submission(self.second, {"p1": SHORT["p1"], "p2": LONG["p2"],
                                            "p3": LONG["p3"]})
        summary = best_of(self.puzzles, [self.first, self.second], self.output)
        self.assertEqual(summary["score"], 4)
        self.assertEqual(summary["max_steps"], 2)
        self.assertEqual(summary["winner_counts"][str(self.first)], 1)
        self.assertEqual(summary["winner_counts"][str(self.second)], 2)
        self.assertEqual(self.rows(), [
            ("p1", SHORT["p1"]), ("p2", SHORT["p2"]), ("p3", LONG["p3"]),
        ])
        report = verify(self.puzzles, self.output)
        self.assertEqual((report["validated"], report["score"]), (3, 4))
        self.assertEqual(summary["output"]["sha256"], report["submission_sha256"])
        for item in summary["inputs"]:
            self.assertEqual(item["shortest"] + item["longer"], 3)
            self.assertLessEqual(item["sole_shortest"], item["chosen"])
            self.assertLessEqual(item["chosen"], item["shortest"])

    def test_equal_programs_are_counted_and_expected_score_is_enforced(self):
        self.write_submission(self.first, SHORT)
        self.write_submission(self.second, SHORT)
        summary = best_of(self.puzzles, [self.first, self.second], self.output,
                          expect_score=3)
        self.assertEqual(summary["winner_counts"][str(self.first)], 0)
        self.assertEqual(summary["winner_counts"][str(self.second)], 3)
        self.assertEqual(summary["inputs"][0]["identical_to_output"], 3)
        self.assertTrue(summary["expect_score"]["ok"])

    def test_wrong_expectation_does_not_publish_an_output(self):
        self.write_submission(self.first, SHORT)
        self.write_submission(self.second, LONG)
        with self.assertRaisesRegex(ValueError, "expected score"):
            best_of(self.puzzles, [self.first, self.second], self.output, 99)
        self.assertFalse(self.output.exists())

    def test_existing_output_is_never_overwritten(self):
        self.write_submission(self.first, SHORT)
        self.write_submission(self.second, LONG)
        self.output.write_text("sentinel", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            best_of(self.puzzles, [self.first, self.second], self.output)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "sentinel")

    def test_duplicate_input_paths_are_rejected(self):
        self.write_submission(self.first, SHORT)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            best_of(self.puzzles, [self.first, self.first], self.output)


if __name__ == "__main__":
    unittest.main()
