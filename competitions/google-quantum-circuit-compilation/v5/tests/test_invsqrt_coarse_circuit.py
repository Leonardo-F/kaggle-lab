"""Simulation checks for the first V5 Invsqrt circuit block (coarse phase only)."""

from __future__ import annotations

import unittest

import kickmix as km
import numpy as np

from v5.invsqrt import model
from v5.invsqrt.circuit import WIDTH, build_coarse_only


class InvsqrtCoarseCircuitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.circuit = build_coarse_only()

    def test_x_restored_and_coarse_phase_matches_model(self):
        xs = np.array([1, 2, 3, 4, 17, 255, 256, 1023, 1024, 12345, 179198,
                       model.MAX_X], dtype=np.int64)
        sim = km.Simulator(batch_size=len(xs), seed=7)
        sim.clear_for_shot()
        bits = ((xs[None, :] >> np.arange(WIDTH)[:, None]) & 1).astype(bool)
        sim.write_across_shots(self.circuit.register_data['x'], bits)
        sim.do(self.circuit)
        read = sim.read_across_shots(self.circuit.register_data['x']).astype(np.int64)
        got_x = (read << np.arange(WIDTH)[:, None]).sum(axis=0)
        np.testing.assert_array_equal(got_x, xs)
        address, _, k, _ = model.normalize(xs)
        expected = (model.MODEL['A'][address] << k) % model.SCALE
        for i in range(len(xs)):
            phase = sim.read_shot_phase(i)
            got = int(round(float(phase) / 2 * model.SCALE)) % model.SCALE
            self.assertEqual(got, int(expected[i]), f'x={int(xs[i])}')


if __name__ == '__main__':
    unittest.main()
