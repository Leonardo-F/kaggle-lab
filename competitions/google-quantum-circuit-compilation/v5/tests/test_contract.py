"""Contract, cost, and import-hygiene tests for the V5 clean-room slice."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest

from v5.common.cost import (
    dfthcsos_cost, dqi_cost, dqi_repetition, invsqrt_cost, overall_score,
)
from v5.spec import REFERENCE_COSTS


ROOT = Path(__file__).resolve().parents[2]  # competition directory


class CostTests(unittest.TestCase):
    def test_reference_overall_is_one(self):
        self.assertAlmostEqual(overall_score(REFERENCE_COSTS), 1.0)

    def test_historical_v37_combination(self):
        v37 = {'invsqrt': 304936.67284536624,
               'dqi': 1013400295213.0432,
               'dfthcsos': 2071095156.034772}
        self.assertAlmostEqual(overall_score(v37), 6.432109817661555, places=12)

    def test_v4_historical_combination(self):
        v4 = {'invsqrt': 258237.0515477012,
              'dqi': 996155842651.5631,
              'dfthcsos': 1673067618.9530761}
        self.assertAlmostEqual(overall_score(v4), 7.341710432748212, places=12)

    def test_formula_shapes(self):
        self.assertEqual(invsqrt_cost(10, 100, 4), 1010.0)
        self.assertAlmostEqual(dqi_repetition(0.0), 1.0, places=12)
        self.assertGreater(dqi_repetition(0.001), 1.2)
        self.assertGreater(dqi_cost(10, 100, 0.01), 0)
        self.assertAlmostEqual(dfthcsos_cost(4.0, 50.0, 1000, 100), 4.0 ** 0.5 * 96 ** 0.5 * 1e5)


class ImportHygieneTests(unittest.TestCase):
    """V5 must not import the legacy algorithms/experiments/qcc modules."""

    FORBIDDEN = {'algorithms', 'experiments', 'qcc', 'benchmarking'}

    def test_no_legacy_imports(self):
        v5_root = ROOT / 'v5'
        offenders = []
        for path in sorted(v5_root.rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name.split('.')[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module.split('.')[0]]
                for name in names:
                    if name in self.FORBIDDEN:
                        offenders.append((str(path.relative_to(ROOT)), name))
        self.assertEqual(offenders, [])

    def test_v5_has_no_references_to_old_modules(self):
        v5_root = ROOT / 'v5'
        legacy = ('algorithms.', 'experiments.', 'qcc.')
        for path in sorted(v5_root.rglob('*.py')):
            if 'tests' in path.parts:
                continue
            text = path.read_text(encoding='utf-8')
            for token in legacy:
                self.assertNotIn(token, text, f'{path} mentions {token}')


if __name__ == '__main__':
    unittest.main()
