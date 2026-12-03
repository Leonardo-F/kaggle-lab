import csv
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SANTA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANTA / "src"))
from algorithms import structural, structural_recipes
from algorithms.native.build import ensure_built
from algorithms.solver import SOLVER_VERSION, routes_for, solve_group
from verify import verify

TINY = dict(id="tiny", starting_values="[3]", targets="[9,27]", value_limit="100", registers="48")
STRUCTURED = dict(id="structured", starting_values="[2,3]",
                  targets="[44521,47053,47897,49729,50621,51529,94109,143689,101242]",
                  value_limit="100000000", registers="48")


def write_puzzle(path, row):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)


class R08Tests(unittest.TestCase):
    def test_partial_graph_keeps_only_reachable_ancestry(self):
        graph = {5: ("+", 2, 3), 6: ("*", 2, 3), 25: ("*", 5, 5)}
        self.assertEqual(list(structural.ordered_subgraph(graph, [25], {2, 3})), [5, 25])

    def test_frozen_models_and_menu_cover_the_structured_fixture(self):
        models = structural.scan(STRUCTURED)
        model = models[0]
        self.assertAlmostEqual(model[0], 46.381542248259066)
        self.assertEqual(len(model[2]), 9)
        for clusters in (False, True):
            with self.subTest(clusters=clusters):
                options, hits = structural_recipes.menus(STRUCTURED, models, clusters=clusters)
                self.assertEqual(len(hits), 9)
                self.assertEqual(sum(map(len, options.values())), 18)
                plan = structural_recipes.choose(STRUCTURED, options)
                self.assertAlmostEqual(structural_recipes.plan_cost(STRUCTURED, plan), 16.545454545454547)

    def test_experimental_route_keeps_default_and_v11(self):
        self.assertEqual(SOLVER_VERSION, "v12")
        self.assertEqual(tuple(routes_for("v11")), ("r8", "basis"))
        self.assertEqual(tuple(routes_for("v12")), ("r8", "basis", "adaptive"))
        self.assertEqual(tuple(routes_for("v13")), ("structural",))

    def test_cli_v13_checkpoints_are_version_bound_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            puzzles, output, checkpoint = (work / name for name in ("puzzles.csv", "r08.csv", "r08.sqlite"))
            write_puzzle(puzzles, TINY)
            cmd = [sys.executable, str(SANTA / "src/graph_solver.py"), str(puzzles),
                   "--output", str(output), "--checkpoint", str(checkpoint), "--jobs", "1"]

            def invoke(*flags):
                return subprocess.run(cmd + list(flags), capture_output=True, text=True, timeout=120)

            start = invoke("--version", "v13", "--stop-after", "1")
            self.assertEqual(start.returncode, 0, start.stderr)
            self.assertFalse(output.exists())
            for flags in ((), ("--version", "v11")):
                with self.subTest(flags=flags):
                    wrong = invoke("--resume", *flags)
                    self.assertEqual(wrong.returncode, 2)
                    self.assertIn("checkpoint fingerprint changed", wrong.stderr)
                    self.assertFalse(output.exists())

            resumed = invoke("--version", "v13", "--resume")
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(verify(puzzles, output)["score"], 2)
            with sqlite3.connect(checkpoint) as db:
                meta, = db.execute("SELECT value FROM metadata").fetchone()
                route, payload = db.execute("SELECT route, payload FROM groups").fetchone()
            self.assertEqual(json.loads(meta)["version"], "v13")
            self.assertEqual(route, "structural")
            programs = json.loads(payload)["programs"]
            self.assertIn("r25/initial_graph", programs)
            self.assertEqual(sum(name.startswith("r03/walk_") for name in programs), 3)

    def test_real_structured_search_replays_every_candidate(self):
        ensure_built()
        group = solve_group("structural", STRUCTURED, version="v13")
        programs = group["programs"]
        self.assertEqual(tuple(dict.fromkeys(name.partition("/")[0] for name in programs)),
                         ("r25", "r03", "cluster", "fit", "joint", "new_union", "old_union", "repeat"))
        self.assertTrue({"fit", "joint", "cluster", "old_union/union", "new_union/union"} <= programs.keys())
        for route in ("r03", "old_union", "new_union", "repeat"):
            self.assertTrue({f"{route}/walk_{i}" for i in range(3)} <= programs.keys())
        with tempfile.TemporaryDirectory() as directory:
            puzzle = Path(directory) / "puzzles.csv"
            output = Path(directory) / "one.csv"
            write_puzzle(puzzle, STRUCTURED)
            for label, program in programs.items():
                with self.subTest(candidate=label):
                    with output.open("w", newline="", encoding="utf-8") as stream:
                        csv.writer(stream).writerows([("id", "program"), (STRUCTURED["id"], json.dumps(program))])
                    self.assertEqual(verify(puzzle, output)["score"], group["scores"][label])
