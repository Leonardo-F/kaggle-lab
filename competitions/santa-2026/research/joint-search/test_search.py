"""Integration checks on tiny invented register puzzles."""
import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from capture import records

from choose import choose
from run import compute, encode, main, verify
from audit import marginal, statistics, TARGET
from inputs import has_band, starts
from milestone import enough
from plan import dependencies, load


class Selection(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.folder = Path(sandbox.name)
        self.out = self.folder / "result.csv"
        self.puzzles = self.file("puzzles", [
            ("id", "starting_values", "targets", "value_limit", "registers"),
            ("a", "[3,4]", "[9,12]", 1000, 3),
            ("b", "[4,7]", "[7]", 1000, 4),
        ])
        self.subset = self.file("subset", [
            ("id", "starting_values", "targets", "value_limit", "registers"),
            ("a", "[3,4]", "[9,12]", 1000, 3),
        ])
        self.long = encode([["+", 0, 0, 2], ["+", 0, 2, 2], ["*", 0, 1, 1]])
        self.short = encode([["*", 0, 0, 2], ["*", 0, 1, 0]])
        self.tie = encode([["*", 0, 0, 2], ["*", 0, 1, 1]])
        self.full = self.file("full", [("id", "program"), ("a", self.long), ("b", "[]")])
        self.extra = self.file("extra", [("id", "program"), ("a", self.short)])
        self.other = self.file("other", [("id", "program"), ("a", self.tie), ("b", "[]")])

    def file(self, stem, raw):
        path = self.folder / (stem + ".csv")
        with path.open("w", newline="") as f:
            csv.writer(f).writerows(raw)
        return path

    def test_partial_coverage_and_first_tie(self):
        r = choose(self.puzzles, self.out, [(self.puzzles, self.full),
                                            (self.subset, self.extra),
                                            (self.puzzles, self.other)])
        self.assertEqual(r["rows"]["a"], dict(choice=1, steps=2, inputs=[3, 2, 2]))
        self.assertEqual(r["rows"]["b"], dict(choice=0, steps=0, inputs=[0, None, 0]))
        self.assertEqual(r["validation"], verify(self.puzzles, self.out))
        self.assertEqual(r["validation"]["score"], 2)
        with self.out.open(newline="") as f:
            self.assertEqual(next(csv.DictReader(f))["program"], self.short)
        with self.assertRaises(FileExistsError):
            choose(self.puzzles, self.out, [(self.puzzles, self.full)])

    def test_fail_closed(self):
        duplicate = self.file("bad_id", [("id", "program"), ("a", self.short), ("a", self.tie)])
        invalid = self.file("bad_op", [("id", "program"), ("a", '[["+",0,2,1]]')])
        stale = self.file("stale", [
            ("id", "starting_values", "targets", "value_limit", "registers"),
            ("a", "[3,4]", "[9]", 1000, 3),
        ])
        for invalid_input in [(self.subset, duplicate), (self.subset, invalid),
                              (stale, self.extra), (self.puzzles, self.extra)]:
            with self.assertRaises(ValueError):
                choose(self.puzzles, self.out, [(self.puzzles, self.full), invalid_input])
        with self.assertRaises(ValueError):
            choose(self.puzzles, self.out, [(self.subset, self.extra)])
        self.assertFalse(self.out.exists())

    def test_resume_requires_same_search(self):
        args = SimpleNamespace(puzzles=self.puzzles, output=self.out, input=[self.full, self.other],
                               jobs=2, exe=None, params=[], ids=None, take=None, seed=1)
        with contextlib.redirect_stdout(io.StringIO()):
            main(args)
            original = self.out.read_bytes()
            args.output = self.folder / "resume.csv"
            data = self.out.with_suffix(".work").read_text().splitlines(True)
            checkpoint = args.output.with_suffix(".work")
            checkpoint.write_text(data[0])
            args.seed += 1
            with self.assertRaises(ValueError):
                main(args)
            args.seed -= 1
            bad = json.loads(data[0])
            bad[1][2] = {"forged": 1}
            checkpoint.write_text(encode(bad) + "\n")
            with self.assertRaises(ValueError):
                main(args)
            checkpoint.write_text(data[0])
            main(args)
            self.assertEqual(args.output.read_bytes(), original)

    def test_capture_respects_original_job_and_subset(self):
        exe = self.folder / "tools" / "refine"
        exe.parent.mkdir()
        exe.write_text("synthetic binary digest")
        args = SimpleNamespace(puzzles=self.puzzles, output=self.out, input=[], jobs=1,
                               exe=exe, params=["4"], ids=None, take=None, seed=11, timeout=2)

        def solve(row, *_):
            return (json.loads(self.short) if row["id"] == "a" else []), {}

        with patch("run.compute", side_effect=solve), contextlib.redirect_stdout(io.StringIO()):
            main(args)
        source = dict(tool="refine", domain="puzzles", params=[4], seed=11)
        view = dict(name="projection", source="result", domain="subset")
        with patch("capture.load", return_value={"result": source}):
            program, meta = records(self.folder, view, [])
            self.assertEqual(program, {"a": json.loads(self.short)})
            self.assertEqual(meta["count"], 1)
            source["seed"] += 1
            with self.assertRaises(ValueError):
                records(self.folder, view, [])
            source["seed"] -= 1
            self.out.with_suffix(".work").write_text("")
            with self.assertRaises(ValueError):
                records(self.folder, view, [])

    def test_accounting(self):
        # This row has improvements on both branches. Do not credit the
        # overlapping part twice, even if more than one optimizer found it.
        split = marginal(132, 130, 127, 125, 124)
        self.assertEqual(split, dict(new_solver=2, fresh_optimizer=3,
                                     history_optimizer=2, mixed_optimizer=1))
        self.assertEqual(sum(split.values()), 8)
        self.assertEqual(sum(marginal(19, 27, 21, 19, 19).values()), 0)
        with self.assertRaises(ValueError):
            marginal(10, 9, 7, 10, 8)

    def test_goal_is_strict(self):
        def example(steps):
            record = {name + "_steps": steps for name in
                      ("archive", "solvers", "fresh", "historic", "best")}
            for name in ("archive_root", "solvers_root", "fresh_root", "fresh_last",
                         "best_root", "best_source", "best_last"):
                record[name] = "test"
            record.update(marginal(*([steps] * 5)))
            record["saved"] = 0
            return statistics([record])

        self.assertFalse(enough(136743, 135744))
        self.assertTrue(enough(136743, 135743))
        self.assertFalse(enough(130143, 130000))
        self.assertTrue(enough(130143, 129999))
        self.assertEqual(TARGET, 130000)
        self.assertFalse(example(130000)["beats_target"])
        self.assertEqual(example(130000)["shortfall_to_pass"], 1)
        self.assertTrue(example(129999)["beats_target"])
        self.assertEqual(example(129999)["shortfall_to_pass"], 0)

    def test_band_split_uses_puzzle_only(self):
        def row(count, scale=12):
            return dict(starting_values="[9,40]", targets=encode(
                list(range(10**(scale-1), 10**(scale-1) + count)) + [99, 10000]))
        self.assertEqual(starts(row(14)), 40)
        self.assertFalse(has_band(row(13)))
        self.assertFalse(has_band(row(15, 11)))
        for digits in (12, 15, 18):
            self.assertTrue(has_band(row(14, digits)))

    def test_fresh_plan_does_not_read_archive(self):
        stages = load()
        self.assertNotIn("h142224", dependencies(stages, ["wzero"]))
        self.assertIn("h142224", dependencies(stages, ["mix1"]))
        for name in ("rawwhole", "rawcli", "fconn4", "localSolvers", "localFresh"):
            self.assertNotIn("h142224", dependencies(stages, [name]))
        for name in ("free96raw", "ladder44raw", "richraw", "bands88raw", "compactraw"):
            raw = stages[name]
            self.assertEqual(raw["params"][3], 0)
            self.assertNotIn("inputs", raw)
        self.assertIn("h142224", dependencies(stages, ["mix7"]))
        self.assertIn("h142224", dependencies(stages, ["localBest"]))
        for item in stages.values():
            if item["tool"] == "capture":
                self.assertEqual(stages[item["source"]].get("inputs"), item.get("inputs"))

    def test_native_smoke(self):
        import os
        tools = os.getenv("JOINT_TOOLS")
        if not tools:
            self.skipTest("set JOINT_TOOLS to the output directory from build.py")
        row = dict(id="test", starting_values="[3,4]", targets="[9,12]",
                   value_limit="1000", registers="3")
        chain = encode([["/", 0, 0, 2], ["+", 2, 2, 2], ["*", 0, 2, 2],
                        ["+", 0, 2, 2], ["*", 0, 1, 1]])
        for name, params, seed in (("cold", "2 5 1 0 6 0.76", None),
                                   ("latent", "2 5 1 8 0.62", None),
                                   ("split", "1 5 7 0", chain),
                                   ("ladder", "2 5 1 5 0.6 31", None),
                                   ("refine", "2 5 1 8 0.6 31 20", None),
                                   ("bands", "3 5 1 4 0.6 31 16", None),
                                   ("reconnect", "60 8 7 3 1 4 28", chain),
                                   ("exclusion", "15 4 60 4 6 5", chain),
                                   ("cascade", "10 170 3 2 1 5 500 6", chain),
                                   ("walk", "20 1000 1 3 6 500 6", self.long)):
            with self.subTest(name=name):
                p, _ = compute(row, json.loads(seed) if seed else None, Path(tools) / name,
                               789, params.split(), 10)
                self.assertEqual(len(p), 2)


if __name__ == "__main__":
    unittest.main()
