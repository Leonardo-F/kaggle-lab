"""Tests for the opt-in V16 route, the native proposals and scheduling boundary."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from algorithms.answer_optimizer import SearchConfig, search_answers
from algorithms.common import arithmetic, replay
from algorithms.cone_graph import schedule
from algorithms.construct import native
from algorithms.exchange import EXCHANGE, RESIDUE, beam_priorities
from algorithms.interleave import weave, interleave_priorities
from algorithms.native import build
from algorithms.solver import solve
from verify import verify

ROW = dict(id="tiny", starting_values="[3]", targets="[27]", value_limit="100", registers="4")
LONG = [["+", 0, 0, 1], ["+", 1, 0, 1], ["*", 1, 0, 0]]


class ExchangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build.ensure_built()

    def test_shorten_and_keep_legal_ties(self):
        for strategy in (*EXCHANGE, *RESIDUE):
            with self.subTest(strategy=strategy):
                config = SearchConfig(strategy, trials=4, pair_budget=10)
                result, stats = search_answers(ROW, [LONG], config)
                self.assertEqual(replay(ROW, result), 2)
                self.assertEqual(stats["origin"], strategy)
                self.assertEqual(search_answers(ROW, [LONG], config), (result, stats))
                self.assertEqual(search_answers(ROW, [LONG, result], config)[0], result)
                noop = SearchConfig(strategy, trials=0)
                self.assertEqual(search_answers(ROW, [LONG], noop)[0], LONG)

    def test_duplicate_values_exact_division_and_covered(self):
        row = dict(ROW, starting_values="[3,3]", targets="[1,9,3]")
        program = [["*", 1, 0, 2], ["/", 2, 2, 2], ["*", 0, 0, 0]]
        best, _ = search_answers(row, [program], SearchConfig("exchange-wide"))
        self.assertEqual(replay(row, best), 2)
        self.assertEqual(solve(dict(ROW, targets="[3]"), version="v16")[1], [])
        with self.assertRaises(ValueError):
            search_answers(ROW, [[["/", 0, 2, 0]]], SearchConfig("exchange"))

    def test_reject_bad_graphs_and_pressure_failure(self):
        cfg = SearchConfig("exchange-beam")
        with patch("algorithms.answer_optimizer.propose_exchange",
                   return_value=({27: ("*", 27, 3)}, {})):
            result, stats = search_answers(ROW, [LONG], cfg)
            self.assertEqual(result, LONG)
            self.assertEqual(stats["invalid_graphs"], 1)
        with patch("algorithms.answer_optimizer.schedule", return_value=None), \
             patch("algorithms.answer_optimizer.compile_candidate", side_effect=ValueError):
            result, stats = search_answers(ROW, [LONG], cfg)
            self.assertEqual(result, LONG)
            self.assertEqual(stats["schedule_failures"], 1)

    def test_beam_counts_distinct_operands_and_last_use(self):
        g = {9: ("*", 3, 3), 27: ("*", 9, 3)}
        q = ([3], [9, 27], 100, 2)
        rank = beam_priorities(q, g, list(g))
        self.assertEqual(rank, {9: 0, 27: 1})
        self.assertEqual(len(schedule(q, g, rank)), 2)
        self.assertIsNone(beam_priorities((*q[:3], 1), g, list(g)))

    def test_interleaving_matches_exhaustive_feasibility(self):
        # Column 1,2 are starting values. Each chain must retain its order.
        from itertools import combinations
        a, b = [4, 8, 16], [32, 64, 128]
        for deps in ({4: 1, 8: 4, 16: 8, 32: 2, 64: 32, 128: 64},
                     {4: 3, 8: 4 | 32, 16: 8, 32: 2, 64: 32 | 8, 128: 64 | 4}):
            def peak(seq):
                produced, need = 3, 0
                for i, x in enumerate(seq):
                    if deps[x] & ~produced:
                        return 999
                    future = 0
                    for y in seq[i+1:]:
                        future |= deps[y]
                    need = max(need, (future & produced).bit_count() + 1)
                    produced |= x
                return need

            def merge(slots):
                left, right = iter(a), iter(b)
                return [next(left if i in slots else right) for i in range(6)]

            optimum = min(peak(merge(s)) for s in combinations(range(6), 3))
            for registers in range(2, 6):
                seq, ok = weave((a, b), deps, 3, registers)
                self.assertEqual(ok, optimum <= registers)
                self.assertEqual(ok, peak(seq) <= registers)
                self.assertEqual([x for x in seq if x in a], a)
                self.assertEqual([x for x in seq if x in b], b)
        g = {9: ("*", 3, 3), 27: ("*", 9, 3)}
        q = ([3], [27], 100, 2)
        rank = interleave_priorities(q, g, [27, 9])
        self.assertEqual(len(schedule(q, g, rank)), 2)

    def test_residue_exactness_and_limit(self):
        pool = [3, 7, 19, 10**18-1]
        for target in (1, 9, 27, 7*19-3, 7*19+3, 10**18-4):
            data = " ".join(map(str, [10**18, len(pool), 1, *pool, target]))
            path, _ = native("residue", [3, 8], data)
            have = set(pool)
            for value, (op, x, y) in path.items():
                self.assertTrue({x, y} <= have)
                self.assertEqual(arithmetic(op, x, y), value)
                self.assertTrue(1 <= value <= 10**18)
                have.add(value)
            self.assertIn(target, have)
        self.assertEqual(native("residue", [1, 1], "100 1 1 3 27")[0], {})

    def test_native_cli_checkpoint_and_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            p, seed, out, db = (Path(folder) / s for s in ("p.csv", "s.csv", "o.csv", "db"))
            with p.open("w", newline="") as f:
                writer = csv.DictWriter(f, list(ROW))
                writer.writeheader()
                writer.writerow(ROW)
            with seed.open("w", newline="") as f:
                csv.writer(f).writerows([["id", "program"], ["tiny", json.dumps(LONG)]])
            cmd = [sys.executable, str(ROOT / "src/graph_solver.py"), str(p),
                   "--mode", "optimize", "--baseline", str(seed), "--output", str(out),
                   "--jobs", "1", "--checkpoint", str(db), "--strategy", "exchange"]
            subprocess.run(cmd + ["--stop-after", "1"], check=True, capture_output=True)
            self.assertFalse(out.exists())
            rejected = subprocess.run(cmd + ["--resume", "--seed", "17"],
                                      capture_output=True, text=True)
            self.assertIn("fingerprint changed", rejected.stderr)
            subprocess.run(cmd + ["--resume"], check=True, capture_output=True)
            self.assertEqual(verify(p, out)["score"], 2)
