"""Numerical checks for the V5 clean-room Invsqrt model."""

from __future__ import annotations

import unittest

import numpy as np

from v5.invsqrt import model


class InvsqrtModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = model.classical_check()

    def test_full_domain_passes_with_margin(self):
        self.assertTrue(self.check['passes'])
        self.assertLess(self.check['max_ratio'], 0.70)

    def test_model_metadata(self):
        self.assertEqual(self.check['count'], model.MAX_X)
        self.assertEqual(self.check['address_bits'], 8)
        self.assertEqual(self.check['residual_bits'], 14)

    def test_small_and_boundary_x(self):
        xs = np.array([1, 2, 3, 4, 5, 17, 255, 256, 1023, 1024, 1 << 20,
                       model.MAX_X - 1, model.MAX_X], dtype=np.int64)
        phase = model.phase_integers(xs)
        target = model.reference_phase_integers(xs)
        diff = phase - target
        diff = np.where(diff >= model.SCALE // 2, diff - model.SCALE, diff)
        tolerance = model.SCALE * (2.0 ** -24) / np.sqrt(xs.astype(np.float64))
        self.assertTrue(np.all(np.abs(diff) < tolerance))

    def test_samples_match_full_domain_check(self):
        xs = np.array([1, 7, 12345, 777777, model.MAX_X], dtype=np.int64)
        ratios = []
        phase = model.phase_integers(xs)
        target = model.reference_phase_integers(xs)
        diff = phase - target
        diff = np.where(diff >= model.SCALE // 2, diff - model.SCALE, diff)
        tolerance = model.SCALE * (2.0 ** -24) / np.sqrt(xs.astype(np.float64))
        ratios = np.abs(diff) / tolerance
        self.assertTrue(np.all(ratios < 0.70))

    def test_coefficients_finite_and_integer(self):
        for key in ('A', 'D', 'C'):
            self.assertEqual(model.MODEL[key].shape, (256,))
            self.assertTrue(np.issubdtype(model.MODEL[key].dtype, np.integer))
        self.assertTrue(np.all(model.MODEL['D'] > 0))


if __name__ == '__main__':
    unittest.main()
