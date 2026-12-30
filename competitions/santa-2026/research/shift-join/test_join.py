"""Synthetic regression checks. No official puzzle input required."""
import json
import subprocess
import unittest
from unittest.mock import patch

import probe


class Tests(unittest.TestCase):
    def test_shared_operand_and_inner_goal_stay(self):
        # 5 is shared, 10 is itself a target even though consumed only by 20.
        r = {"starting_values": "[2,3]", "targets": "[10,20,15]",
             "value_limit": "100", "registers": "8"}
        base = [["+", 0, 1, 2], ["*", 0, 2, 3], ["+", 3, 3, 4], ["*", 1, 2, 5]]
        self.assertEqual(probe.select(r, base), (15, {15}))
        r["targets"] = "[20,15]"
        self.assertEqual(probe.select(r, base), (20, {10, 20}))

    def test_witnesses(self):
        # Several decompositions. Check actual dependencies and all operand signs.
        keys = {1, 2, 7, 27, 22222}
        p = subprocess.run([probe.EXE, "1"], text=True, check=True, capture_output=True,
                           input="155548 900000 7 5 1 2 7 27 22222\n")
        out = list(map(json.loads, p.stdout.splitlines()))
        self.assertEqual(len(out), json.loads(p.stderr)["hits"])
        self.assertEqual(len(out), len({(r["d"], r["q"], r["r"]) for r in out}))
        self.assertTrue(any(r["r"] > r["d"] for r in out))
        for w in out:
            have = set(keys)
            self.assertLessEqual(len(w["steps"]), 7)
            for op, a, b, v in w["steps"]:
                self.assertTrue(a in have and b in have and 1 <= v <= 900000)
                self.assertEqual(probe.arithmetic(op, a, b), v)
                have.add(v)
            self.assertEqual(v, 155548)

    def test_illegal_division_or_dependency(self):
        q = ([2, 3], [11], 100, 8)
        base = [["+", 1, 0, 2], ["+", 2, 1, 3], ["-", 3, 0, 4], ["+", 4, 2, 5]]
        for bad in (["/", 3, 2, 4], ["+", 2, 5, 4]):
            w = dict(d=4, q=2, r=3, product=8, steps=[bad, ["*", 4, 2, 8], ["+", 8, 3, 11]])
            with self.assertRaises(ValueError):
                probe.apply_steps(q, base, 11, {5, 6, 8, 11}, w)

    def test_no_spill_fallback(self):
        q = ([2, 3], [20], 100, 4)
        g = {5: ("+", 2, 3), 10: ("*", 5, 2), 20: ("+", 10, 10)}
        with patch.object(probe, "schedule", return_value=None):
            p, method = probe.allocate(q, g, {})
        self.assertEqual(method, "regc_stage3")
        self.assertEqual(probe.graph(q, p)[0], g)

    def test_bad_dictionary(self):
        p = subprocess.run([probe.EXE, "1"], text=True, capture_output=True,
                           input="21 100 5 3 1 2 21\n")
        self.assertNotEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
