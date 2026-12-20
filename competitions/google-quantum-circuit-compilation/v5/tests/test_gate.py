"""Gate tests: the recorded V5 v1 triple must validate and beat the V4 gate."""

from __future__ import annotations

import unittest

from v5.gate import DEFAULT_RECEIPTS, evaluate


class GateTests(unittest.TestCase):
    def test_default_triple_passes(self):
        report = evaluate(DEFAULT_RECEIPTS)
        self.assertEqual(report['failures'], [])
        self.assertTrue(report['gate_passed'])
        self.assertTrue(report['above_v4_best'])
        self.assertAlmostEqual(report['overall_score'], 7.649034990414156, places=12)
        self.assertEqual(report['tasks']['invsqrt']['verified_shots'], 200540928)
        self.assertEqual(report['tasks']['dqi']['verified_shots'], 102400)
        self.assertEqual(report['tasks']['dfthcsos']['verified_shots'], 254464)


if __name__ == '__main__':
    unittest.main()
