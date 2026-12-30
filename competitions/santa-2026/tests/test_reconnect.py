"""Production V17 strategy: strict improvement, provenance and CLI wiring."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SANTA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SANTA / "src"))
from algorithms import reconnect
from algorithms import v17f
from algorithms.answer_optimizer import SearchConfig, search_answers
from algorithms.native import build
from algorithms.optimizer_inputs import optimize_group

ROW = dict(id="tiny", starting_values="[3]", targets="[9,27]", value_limit="100", registers="48")
LONG = [["*", 0, 0, 2], ["+", 0, 0, 3], ["*", 2, 0, 4]]
SHORT = [["*", 0, 0, 1], ["*", 1, 0, 1]]
CONFIG = SearchConfig(strategy=reconnect.STRATEGY)
COUNTS = json.dumps(dict(cuts=1, multi=1, proposals=1, accepted=1, uphill=0, wins=1))
DAG = "2\n9 * 3 3\n27 * 9 3\n"


class ReconnectTests(unittest.TestCase):
    def test_defaults_and_frozen_seed(self):
        self.assertEqual((SearchConfig().strategy, SearchConfig().seed, SearchConfig().trials),
                         ("r22", 20261210, 12))
        self.assertEqual((CONFIG.seed, CONFIG.trials), (604731, 2600))
        self.assertEqual(reconnect.child_seed("tiny", CONFIG.seed),
                         (CONFIG.seed + int(hashlib.sha256(b'"tiny"').hexdigest()[:8], 16)) & 0xffffffff)

    def test_improvement_and_tie(self):
        with patch("algorithms.reconnect.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, DAG, COUNTS)) as run:
            result = optimize_group(ROW, [LONG], CONFIG)
            self.assertEqual(result["scores"]["winner"], 2)
            self.assertEqual(result["optimization"]["origin"], reconnect.STRATEGY)
            self.assertEqual(run.call_args.args[0][3:], ["2600", "17", "15", "5", "2", "9", "520"])
            program, stats = search_answers(ROW, [SHORT, LONG], CONFIG)
            self.assertEqual(program, SHORT)
            self.assertEqual(stats["origin"], "input")

    def test_fallbacks(self):
        cases = [
            (subprocess.TimeoutExpired("native", 1), None, "native_timeouts"),
            (None, subprocess.CompletedProcess([], 1, "", ""), "native_failures"),
            (None, subprocess.CompletedProcess([], 0, "bad\n", COUNTS), "invalid_graphs"),
            (None, subprocess.CompletedProcess([], 0, DAG, COUNTS), "schedule_failures"),
            (None, subprocess.CompletedProcess([], 0, DAG, COUNTS), "replay_failures"),
        ]
        for error, result, reason in cases:
            with self.subTest(reason=reason), patch("algorithms.reconnect.subprocess.run",
                    side_effect=error, return_value=result):
                if reason in ("schedule_failures", "replay_failures"):
                    with patch("algorithms.reconnect.schedule",
                               return_value=None if reason == "schedule_failures" else []):
                        program, stats = search_answers(ROW, [LONG], CONFIG)
                else:
                    program, stats = search_answers(ROW, [LONG], CONFIG)
                self.assertEqual(program, LONG)
                self.assertEqual(stats["origin"], "input")
                self.assertEqual(stats[reason], 1)
                self.assertEqual(stats["reconnect_fallbacks"], 1)

    def test_header_fingerprints(self):
        for name in ("reconnect_multi", "reconnect", "refine", "beam", "shelf", "network", "walk", "arrange"):
            self.assertIn(name + ".hpp", build.source_files())

    def test_v17f_frozen_schedule(self):
        config = SearchConfig(strategy=v17f.STRATEGY)
        self.assertEqual(len(v17f.ROUNDS), 11)
        self.assertEqual(v17f.ROUNDS[0][2:], (604717, 1620, (12, 7, 4, 2, 7, 310)))
        self.assertEqual(v17f.ROUNDS[-1][2:], (604727, 2600, (17, 15, 5, 2, 9, 520)))
        with patch("algorithms.reconnect.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, DAG, COUNTS)) as run:
            program, stats = search_answers(ROW, [LONG], config)
        self.assertEqual(len(program), 2)
        self.assertEqual(run.call_count, 11)
        self.assertEqual(stats["origin"], "v17-f:R04")
        self.assertEqual(stats["rounds"][0]["round"], "R04")

    def test_real_cli_checkpoint_and_mode(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            p, b, out, db = (folder / f for f in ("p.csv", "seed.csv", "out.csv", "run.db"))
            with p.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(ROW))
                writer.writeheader()
                writer.writerow(ROW)
            with b.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerows([["id", "program"], ["tiny", json.dumps(LONG)]])
            command = [sys.executable, str(SANTA / "src/graph_solver.py"), str(p),
                       "--baseline", str(b), "--strategy", reconnect.STRATEGY,
                       "--jobs", "1", "--output", str(out), "--checkpoint", str(db)]

            def invoke(mode, *args):
                return subprocess.run(command + ["--mode", mode, *args], capture_output=True,
                                      text=True, timeout=300)
            self.assertEqual(invoke("hybrid").returncode, 2)
            self.assertEqual(invoke("optimize", "--pair-budget", "1").returncode, 2)
            partial = invoke("optimize", "--trials", "1", "--stop-after", "1")
            self.assertEqual(partial.returncode, 0, partial.stderr)
            self.assertFalse(out.exists())
            self.assertIn("fingerprint changed", invoke("optimize", "--trials", "2", "--resume").stderr)
            final = invoke("optimize", "--trials", "1", "--resume")
            self.assertEqual(final.returncode, 0, final.stderr)
            report = json.loads(final.stdout[final.stdout.index("{"):])
            self.assertEqual(report["score"], 2)
            self.assertEqual(report["optimization"]["search_savings"], 1)
            self.assertEqual(report["optimization"]["reconnect_fallbacks"], 0)


if __name__ == "__main__":
    unittest.main()
