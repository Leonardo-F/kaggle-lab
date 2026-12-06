import csv
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SANTA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANTA / "src"))
from algorithms import postprocess
from algorithms.common import replay, unpack
from algorithms.solver import SOLVER_VERSION, routes_for
from verify import verify

PUZZLE = dict(id="example", starting_values="[3,7]", targets="[100,103,107]",
              value_limit="120", registers="6")
BASE = [["+", 0, 1, 2], ["*", 2, 2, 3], ["+", 3, 2, 4], ["-", 4, 1, 5], ["-", 4, 0, 5]]


class R09Tests(unittest.TestCase):
    def test_fixed_topology_compiles_a_shorter_legal_program(self):
        program, _, _ = postprocess.search_fixed_order(unpack(PUZZLE), BASE, .12)
        self.assertEqual(len(program), 4)
        result = postprocess.refine(PUZZLE, BASE, "shared")
        self.assertEqual(result["scores"], {"v13": 5, "fixed_milp": 4})
        self.assertEqual(result["programs"]["fixed_milp"], program)

    def test_frozen_greedy_budget_is_restricted_to_independent(self):
        for family in ("independent", "multiplicative"):
            with self.subTest(family=family), patch.object(postprocess, "greedy", return_value=BASE) as greedy:
                self.assertEqual(postprocess.refine(PUZZLE, BASE, family)["scores"]["v13"], 5)
                if family == "independent":
                    greedy.assert_called_once_with(unpack(PUZZLE), BASE, .07, postprocess.seed_for("example"))
                else:
                    greedy.assert_not_called()
        self.assertEqual(postprocess.seed_for("scored_0050"), 140656)

    def test_real_greedy_catalog_on_an_independent_puzzle(self):
        row = dict(PUZZLE, id="scored_0002", starting_values="[2,3]", targets="[5,10,7]",
                   value_limit="100")
        base = [["+", 0, 1, 2], ["*", 2, 0, 3], ["*", 1, 1, 4], ["-", 4, 0, 5]]
        result = postprocess.refine(row, base, "independent")
        self.assertEqual(min(result["scores"].values()), 3)
        for stage, program in result["programs"].items():
            self.assertEqual(replay(row, program), result["scores"][stage])

    def test_route_is_opt_in(self):
        self.assertEqual(SOLVER_VERSION, "v12")
        self.assertEqual(tuple(routes_for("v11")), ("r8", "basis"))
        self.assertEqual(tuple(routes_for("v12")), ("r8", "basis", "adaptive"))
        self.assertEqual(tuple(routes_for("v13")), ("structural",))
        self.assertEqual(tuple(routes_for("v14")), ("cone",))

    def test_cli_runs_resumes_and_rejects_changed_family_or_version(self):
        row = dict(PUZZLE, starting_values="[3]", targets="[9,27]", registers="48")
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            puzzles, families, output, checkpoint = [work / name for name in
                ("puzzles.csv", "families.csv", "result.csv", "run.sqlite")]
            with puzzles.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            families.write_text("id,family\nexample,tiny\n")
            cmd = [sys.executable, str(SANTA / "src/graph_solver.py"), str(puzzles),
                   "--output", str(output), "--checkpoint", str(checkpoint), "--jobs", "1"]
            v14 = ["--version", "v14", "--families", str(families)]

            def invoke(*flags):
                return subprocess.run(cmd + list(flags), capture_output=True, text=True, timeout=120)

            invalid = invoke("--version", "v14")
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("--families is required", invalid.stderr)
            stop = invoke(*v14, "--stop-after", "1")
            self.assertEqual(stop.returncode, 0, stop.stderr)
            self.assertFalse(output.exists())
            families.write_text("id,family\nexample,shared\n")
            for flags in (v14, ["--version", "v13"]):
                wrong = invoke(*flags, "--resume")
                self.assertEqual(wrong.returncode, 2)
                self.assertIn("checkpoint fingerprint changed", wrong.stderr)
                self.assertFalse(output.exists())
            families.write_text("id,family\nexample,tiny\n")
            resume = invoke(*v14, "--resume")
            self.assertEqual(resume.returncode, 0, resume.stderr)
            self.assertEqual(verify(puzzles, output)["score"], 2)
            with sqlite3.connect(checkpoint) as db:
                meta, = db.execute("SELECT value FROM metadata").fetchone()
                route, = db.execute("SELECT route FROM groups").fetchone()
            self.assertEqual(json.loads(meta)["families"], {"example": "tiny"})
            self.assertEqual(route, "cone")
