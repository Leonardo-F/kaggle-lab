import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SANTA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANTA / "src"))
from algorithms.answer_optimizer import SearchConfig, search_answers
from algorithms.optimizer_inputs import OptimizerPlan, read_seed
from algorithms.common import replay
from verify import verify

ROW = dict(id="tiny", starting_values="[3]", targets="[9,27]", value_limit="100", registers="48")
BEST = [["*", 0, 0, 1], ["*", 1, 0, 1]]
LONG = [["*", 0, 0, 2], ["+", 0, 0, 3], ["*", 2, 0, 4]]


def write_puzzles(path):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(ROW))
        writer.writeheader()
        writer.writerow(ROW)


def write_seed(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("id", "program"))
        writer.writerows((identifier, json.dumps(program)) for identifier, program in rows)


class OptimizerTests(unittest.TestCase):
    def test_rewrite_is_replay_checked_deterministic_and_ties_keep_seed(self):
        result, stats = search_answers(ROW, [LONG], SearchConfig())
        self.assertEqual(replay(ROW, result), 2)
        self.assertEqual(stats["origin"], "rewrite")
        self.assertEqual(search_answers(ROW, [LONG], SearchConfig()), (result, stats))
        self.assertEqual(search_answers(ROW, [BEST, LONG], SearchConfig())[0], BEST)

    def test_register_pressure_failure_keeps_the_original(self):
        with patch("algorithms.answer_optimizer.schedule", return_value=None), \
             patch("algorithms.answer_optimizer.compile_candidate", side_effect=ValueError("register pressure")):
            program, stats = search_answers(ROW, [LONG], SearchConfig(strategy="rewrite"))
        self.assertEqual(program, LONG)
        self.assertEqual(stats["schedule_failures"], 1)

    def test_invalid_seeds_and_baseline_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "seed.csv"
            puzzles = {"tiny": ROW, "other": dict(ROW, id="other")}
            for rows, expected in (
                ([("unknown", BEST)], "unknown"),
                ([("tiny", BEST), ("tiny", BEST)], "duplicate"),
                ([("tiny", [["/", 0, 1, 0]])], "uninitialized"),
                ([("tiny", {"not": "a program"})], "instruction arrays"),
            ):
                with self.subTest(rows=rows):
                    write_seed(path, rows)
                    with self.assertRaisesRegex(ValueError, expected):
                        read_seed(path, puzzles)
            write_seed(path, [("other", BEST)])
            with self.assertRaisesRegex(ValueError, "baseline missing"):
                OptimizerPlan.load("optimize", SearchConfig(), [path], puzzles, {"tiny": ROW})

    def test_real_cli_isolates_independent_mode_and_binds_exact_seed_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            puzzles, baseline, candidate, output, checkpoint = (
                folder / name for name in ("p.csv", "baseline.csv", "candidate.csv", "out.csv", "run.db"))
            write_puzzles(puzzles)
            write_seed(baseline, [("tiny", LONG)])
            write_seed(candidate, [("tiny", BEST)])
            cmd = [sys.executable, str(SANTA / "src/graph_solver.py"), str(puzzles),
                   "--jobs", "1", "--output", str(output), "--checkpoint", str(checkpoint)]

            def invoke(*flags):
                return subprocess.run(cmd + list(flags), capture_output=True, text=True, timeout=120)

            inputs = ["--mode", "optimize", "--baseline", str(baseline), "--candidate", str(candidate)]
            independent = invoke("--baseline", str(baseline))
            self.assertEqual(independent.returncode, 2)
            self.assertIn("optimizer inputs", independent.stderr)
            bounded = invoke(*inputs, "--stop-after", "1")
            self.assertEqual(bounded.returncode, 0, bounded.stderr)
            self.assertFalse(output.exists())
            original = candidate.read_bytes()
            candidate.write_bytes(original.replace(b"\r\n", b"\n"))
            for flags in (inputs, []):
                wrong = invoke(*flags, "--resume")
                self.assertEqual(wrong.returncode, 2)
                self.assertIn("checkpoint fingerprint changed", wrong.stderr)
                self.assertFalse(output.exists())
            candidate.write_bytes(original)
            wrong_budget = invoke(*inputs, "--trials", "1", "--resume")
            self.assertEqual(wrong_budget.returncode, 2)
            self.assertIn("checkpoint fingerprint changed", wrong_budget.stderr)
            good = invoke(*inputs, "--resume")
            self.assertEqual(good.returncode, 0, good.stderr)
            report = json.loads(good.stdout[good.stdout.index("{"):])
            provenance = report["optimization"]
            self.assertEqual((provenance["baseline"], provenance["fused"], provenance["search_savings"]),
                             (3, 2, 0))
            self.assertEqual(verify(puzzles, output)["score"], 2)
            original_result = output.read_bytes()
            self.assertEqual(invoke(*inputs, "--resume").returncode, 2)
            self.assertEqual(output.read_bytes(), original_result)

    def test_real_hybrid_cli_reports_the_fresh_solution_separately(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            puzzle, baseline, output = (folder / name for name in ("p.csv", "b.csv", "out.csv"))
            write_puzzles(puzzle)
            write_seed(baseline, [("tiny", LONG)])
            run = subprocess.run(
                [sys.executable, str(SANTA / "src/graph_solver.py"), str(puzzle),
                 "--jobs", "1", "--version", "v13", "--mode", "hybrid", "--baseline", str(baseline),
                 "--output", str(output)], capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stderr)
            p = json.loads(run.stdout[run.stdout.index("{"):])["optimization"]
            self.assertEqual((p["mode"], p["baseline"], p["fused"], p["fresh"], p["pre_search"]),
                             ("hybrid", 3, 3, 2, 2))
            self.assertEqual(verify(puzzle, output)["score"], 2)
