import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from algorithms.adaptive import search_adaptive
from algorithms.solver import routes_for
from algorithms.common import replay

ROW = dict(id="tiny", starting_values="[3]", targets="[9,27]", value_limit="100", registers="48")

class AdaptiveTest(unittest.TestCase):
    def test_preview_adds_route_without_replacing_stable_default(self):
        self.assertEqual(tuple(routes_for("v11")), ("r8", "basis"))
        self.assertEqual(tuple(routes_for("v12")), ("r8", "basis", "adaptive"))

    def test_valid_native_candidate_survives_empty_polish(self):
        with patch("algorithms.adaptive.run_kernel",
                   side_effect=[["2\n9 * 3 3\n27 * 9 3\n"], [], [], [], []]):
            result = search_adaptive(ROW)
        self.assertEqual(result["scores"], {"initial_graph": 2})
        self.assertEqual(replay(ROW, result["programs"]["initial_graph"]), 2)

    def test_invalid_protocol_does_not_become_an_answer(self):
        with patch("algorithms.adaptive.run_kernel", return_value=["2\n9 + 3 3\n27 * 9 3\n"]):
            self.assertEqual(search_adaptive(ROW)["programs"], {})

    def test_empty_adaptive_group_keeps_a_fresh_baseline_candidate(self):
        from algorithms.solver import choose
        from checkpoint import validate_group

        empty = dict(id=ROW["id"], programs={}, scores={})
        program = [["*", 0, 0, 1], ["*", 1, 0, 2]]
        group = dict(id=ROW["id"], programs={"candidate": program}, scores={"candidate": 2})
        validate_group(ROW, empty, "adaptive")
        with self.assertRaises(ValueError):
            validate_group(ROW, empty, "r8")
        self.assertEqual(choose(ROW, {"r8": group, "basis": group, "adaptive": empty}, "v12")[1], program)

    def test_different_candidate_in_preview_can_win(self):
        from algorithms.solver import choose
        slow = [["*", 0, 0, 1], ["*", 0, 0, 2], ["*", 2, 0, 3]]
        fast = [["*", 0, 0, 1], ["*", 1, 0, 2]]
        cases = {key: {"programs": {"case": slow}} for key in ("r8", "basis")}
        cases["adaptive"] = {"programs": {"case": fast}}
        self.assertEqual(choose(ROW, cases, "v12")[2]["winner"], "adaptive/case")

    def test_preview_cli_checkpoint_resume_isolated_from_v11(self):
        import csv
        import sqlite3
        import subprocess
        from tempfile import TemporaryDirectory
        from verify import verify

        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            puzzle, out, db = (Path(directory) / filename for filename in ("p.csv", "out.csv", "run.db"))
            with puzzle.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(ROW))
                writer.writeheader()
                writer.writerow(ROW)
            cmd = [sys.executable, str(root / "src/graph_solver.py"), str(puzzle),
                   "--output", str(out), "--checkpoint", str(db), "--jobs", "2"]
            def call(*extra):
                return subprocess.run(cmd + list(extra), capture_output=True, text=True, timeout=90)

            start = call("--version", "v12", "--stop-after", "2")
            self.assertEqual(start.returncode, 0, start.stderr)
            self.assertFalse(out.exists())
            wrong = call("--resume")
            self.assertNotEqual(wrong.returncode, 0)
            self.assertIn("fingerprint changed", wrong.stderr)
            resume = call("--version", "v12", "--resume")
            self.assertEqual(resume.returncode, 0, resume.stderr)
            self.assertEqual(verify(puzzle, out)["score"], 2)
            with sqlite3.connect(db) as handle:
                routes = {route for route, in handle.execute("SELECT route FROM groups")}
            self.assertEqual(routes, {"r8", "basis", "adaptive"})
