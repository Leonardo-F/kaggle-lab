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
    def test_v12_adds_adaptive_route_to_v11_portfolio(self):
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

    def test_adaptive_candidate_can_win_by_default(self):
        from algorithms.solver import choose
        slow = [["*", 0, 0, 1], ["*", 0, 0, 2], ["*", 2, 0, 3]]
        fast = [["*", 0, 0, 1], ["*", 1, 0, 2]]
        cases = {key: {"programs": {"case": slow}} for key in ("r8", "basis")}
        cases["adaptive"] = {"programs": {"case": fast}}
        self.assertEqual(choose(ROW, cases)[2]["winner"], "adaptive/case")

    def test_default_cli_matches_explicit_v12_and_isolates_v11_checkpoints(self):
        import csv
        import json
        import sqlite3
        import subprocess
        from tempfile import TemporaryDirectory
        from verify import verify

        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            puzzle = directory / "puzzles.csv"
            with puzzle.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(ROW))
                writer.writeheader()
                writer.writerow(ROW)

            def call(name, *extra, ok=True):
                cmd = [sys.executable, str(root / "src/graph_solver.py"), str(puzzle),
                       "--output", str(directory / f"{name}.csv"),
                       "--checkpoint", str(directory / f"{name}.sqlite"), "--jobs", "2"]
                result = subprocess.run(cmd + list(extra), capture_output=True, text=True, timeout=90)
                self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
                return result

            def checkpoint_data(name):
                with sqlite3.connect(directory / f"{name}.sqlite") as db:
                    metadata, = db.execute("SELECT value FROM metadata").fetchone()
                    groups = {}
                    for route, raw in db.execute("SELECT route, payload FROM groups"):
                        payload = json.loads(raw)
                        # Elapsed time is measured independently on each run.
                        payload.pop("seconds", None)
                        groups[route] = payload
                return metadata, groups

            default_output = directory / "default.csv"
            call("default", "--stop-after", "2")
            self.assertFalse(default_output.exists())
            wrong = call("default", "--version", "v11", "--resume", ok=False)
            self.assertIn("fingerprint changed", wrong.stderr)
            self.assertFalse(default_output.exists())
            call("default", "--version", "v12", "--resume")

            call("v12", "--version", "v12")
            self.assertEqual(default_output.read_bytes(), (directory / "v12.csv").read_bytes())
            self.assertEqual(verify(puzzle, default_output)["score"], 2)
            default_data = checkpoint_data("default")
            self.assertEqual(default_data, checkpoint_data("v12"))
            self.assertEqual(set(default_data[1]), {"r8", "basis", "adaptive"})

            call("v11", "--version", "v11", "--stop-after", "1")
            wrong = call("v11", "--resume", ok=False)
            self.assertIn("fingerprint changed", wrong.stderr)
            self.assertFalse((directory / "v11.csv").exists())
            call("v11", "--version", "v11", "--resume")
            self.assertEqual(verify(puzzle, directory / "v11.csv")["score"], 2)
            self.assertEqual(set(checkpoint_data("v11")[1]), {"r8", "basis"})
