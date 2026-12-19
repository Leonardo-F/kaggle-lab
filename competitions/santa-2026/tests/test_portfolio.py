"""The pure portfolio must select per puzzle, then optimize only that selection."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import portfolio_solver


def write_csv(path, header, rows):
    with path.open("w", newline="") as stream:
        table = csv.writer(stream)
        table.writerow(header)
        table.writerows(rows)


class PortfolioTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.puzzles = self.root / "puzzles.csv"
        self.labels = self.root / "labels.csv"
        self.out = self.root / "submission.csv"
        self.work = self.root / "run"
        write_csv(self.puzzles, ("id", "starting_values", "targets", "value_limit", "registers"),
                  [("a", "[2,3]", "[6]", 50, 4), ("b", "[2,3]", "[6]", 50, 4)])
        write_csv(self.labels, ("id", "family"), [("a", "mixed"), ("b", "mixed")])

    def fake_solver(self, command, *, check):
        self.assertTrue(check)
        self.assertEqual(Path(command[2]), self.puzzles)
        short = [["*", 0, 1, 2]]
        long = short + [["+", 2, 0, 2]]
        output = Path(command[command.index("--output") + 1])
        if "--baseline" in command:
            baseline = Path(command[command.index("--baseline") + 1])
            self.assertEqual(baseline, self.work / "combined.csv")
            with baseline.open() as stream:
                self.assertEqual([len(json.loads(row["program"])) for row in csv.DictReader(stream)], [1, 1])
            a, b = short, short
        else:
            self.assertNotIn("--candidate", command)
            self.assertNotIn("--baseline", command)
            a, b = (short, long) if "v14" in command else (long, short)
        write_csv(output, ("id", "program"), [("a", json.dumps(a)), ("b", json.dumps(b))])

    def test_shortest_per_puzzle_then_optimize_only_merged_csv(self):
        with patch.object(portfolio_solver.subprocess, "run", side_effect=self.fake_solver) as solver:
            result = portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work, jobs=2)
        self.assertEqual(solver.call_count, 3)
        self.assertEqual(result["score"], 2)
        self.assertTrue(self.out.is_file())

    def test_resume_rejects_changed_labels(self):
        with patch.object(portfolio_solver.subprocess, "run", side_effect=self.fake_solver):
            portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work, jobs=2)
        self.out.unlink()
        self.labels.write_text("id,family\na,tiny\nb,mixed\n")
        with self.assertRaisesRegex(ValueError, "fingerprint"), patch.object(portfolio_solver.subprocess, "run") as solver:
            portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work, jobs=2, resume=True)
        solver.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_bad_optimizer_csv_does_not_publish(self):
        def faulty(command, *, check):
            self.fake_solver(command, check=check)
            if "--baseline" in command:
                destination = Path(command[command.index("--output") + 1])
                write_csv(destination, ("id", "program"), [("a", "[]"), ("b", "[]")])
        with patch.object(portfolio_solver.subprocess, "run", side_effect=faulty):
            with self.assertRaisesRegex(ValueError, "missing"):
                portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work, jobs=2)
        self.assertFalse(self.out.exists())

    def test_resume_reuses_all_verified_stages(self):
        with patch.object(portfolio_solver.subprocess, "run", side_effect=self.fake_solver):
            initial = portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work, jobs=2)
        self.out.unlink()
        with patch.object(portfolio_solver.subprocess, "run") as solver:
            recovered = portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work, jobs=2, resume=True)
        solver.assert_not_called()
        self.assertEqual(recovered, initial)

    def test_explicit_coverage_mode_fills_only_missing_v14_with_fresh_astra(self):
        def sparse(puzzles, labels, checkpoint, output, jobs):
            self.assertEqual(puzzles, self.puzzles)
            self.assertEqual(labels, self.labels)
            short = json.dumps([["*", 0, 1, 2]])
            write_csv(output, ("id", "program"), [("a", short)])
        with patch.object(portfolio_solver, "_solve_v14_coverage", create=True, side_effect=sparse), \
             patch.object(portfolio_solver.subprocess, "run", side_effect=self.fake_solver) as solver:
            result = portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work,
                                                    jobs=2, allow_missing_v14=True)
        self.assertEqual(solver.call_count, 2)
        self.assertEqual(result["v14_covered"], 1)
        self.assertEqual(result["v14_missing"], 1)
        self.assertEqual(result["score"], 2)

    def test_coverage_mode_does_not_publish_bad_v14_data(self):
        def corrupt(puzzles, labels, checkpoint, output, jobs):
            write_csv(output, ("id", "program"), [("a", "[]")])
        with patch.object(portfolio_solver, "_solve_v14_coverage", create=True, side_effect=corrupt), \
             patch.object(portfolio_solver.subprocess, "run", side_effect=self.fake_solver):
            with self.assertRaisesRegex(ValueError, "missing"):
                portfolio_solver.run_portfolio(self.puzzles, self.labels, self.out, self.work,
                                                jobs=2, allow_missing_v14=True)
        self.assertFalse(self.out.exists())
