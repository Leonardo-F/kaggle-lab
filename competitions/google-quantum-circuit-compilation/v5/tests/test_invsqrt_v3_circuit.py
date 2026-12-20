"""Sample checks for the V5 Invsqrt v3 circuit (build_full from circuit_v3)."""

from __future__ import annotations

import unittest

import kickmix as km
import numpy as np

from v5.invsqrt.circuit_v3 import build_full as build_v3


class InvsqrtV3CircuitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.circuit = build_v3()

    def test_static_resources(self):
        self.assertEqual(self.circuit.num_qubits, 91)
        self.assertEqual(self.circuit.operation_statistics().num_toffoli_like, 1677)

    def test_sample_phases_and_restore(self):
        xs = np.array([1, 2, 3, 4, 17, 255, 256, 1023, 1024, 12345,
                       179198, 708608, 973132, 3133452], dtype=np.int64)
        sim = km.Simulator(batch_size=len(xs), seed=7)
        sim.clear_for_shot()
        bits = ((xs[None, :] >> np.arange(22)[:, None]) & 1).astype(bool)
        sim.write_across_shots(self.circuit.register_data['x'], bits)
        sim.do(self.circuit)
        read = sim.read_across_shots(self.circuit.register_data['x']).astype(np.int64)
        got_x = (read << np.arange(22)[:, None]).sum(axis=0)
        np.testing.assert_array_equal(got_x, xs)
        for i, x in enumerate(xs):
            turns = float(sim.read_shot_phase(i)) / 2
            error = abs(((turns - 1 / np.sqrt(x)) + 0.5) % 1 - 0.5)
            tolerance = 2.0 ** -24 / np.sqrt(x)
            self.assertLess(error / tolerance, 0.93, f'x={int(x)}')


if __name__ == '__main__':
    unittest.main()
