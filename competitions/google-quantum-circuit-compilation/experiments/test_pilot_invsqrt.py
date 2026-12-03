from fractions import Fraction
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algorithms.invsqrt_model import MAX_X


@unittest.skipUnless(importlib.util.find_spec('kickmix'), 'requires kickmix==1.0.0')
class PilotInvSqrtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import kickmix as km
        from algorithms.invsqrt_pilot import build_pilot

        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp_dir.cleanup)
        cls.output = Path(cls.temp_dir.name) / 'submission' / 'invsqrt.kmb'
        build_pilot(cls.output)
        cls.circuit = km.Circuit.from_file(cls.output, format='kmb')

    def test_matches_stable_pilot_binary(self):
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])
        digest = hashlib.sha256(self.output.read_bytes()).hexdigest()
        self.assertEqual(digest, 'c30b596977037552beb43f855525b44e51016eb0feb37b9e610e78c5f90271bc')
        self.assertEqual(self.circuit.num_qubits, 79)
        self.assertEqual(self.circuit.operation_statistics().num_toffoli_like, 3250)

    def test_replays_boundary_phases_and_cleans_workspace(self):
        import kickmix as km

        # Include the one-turn wraparound, exponent transitions, neighboring
        # mantissa intervals and the reported worst input of the one-shot scan.
        points = (1, 2, 3, 4, 1023, 1024, 1025, 262274, 262275, 262276,
                  1048575, 1048576, 1048577, 2097151, 2097152, 2097153, MAX_X)
        wires = [km.q(i) for i in range(self.circuit.num_qubits)]
        tolerance_scale = 1 << 24
        for seed in (29, 123):
            sim = km.Simulator(batch_size=len(points), seed=seed)
            sim.use_same_registers_as(self.circuit)
            for shot, x in enumerate(points):
                sim.write_within_shot('x', shot, x)
            sim.do(self.circuit)
            for shot, x in enumerate(points):
                with self.subTest(seed=seed, x=x):
                    self.assertEqual(sim.read_within_shot(wires, shot, out=int), x)
                    phase = Fraction(sim.read_shot_phase(shot), 2) % 1
                    if x == 1 and phase < Fraction(1, 2):
                        phase += 1
                    # Exact form of |phase * sqrt(x) - 1| <= 2**-24.
                    scaled_square = x * (phase.numerator * tolerance_scale) ** 2
                    lower = ((tolerance_scale - 1) * phase.denominator) ** 2
                    upper = ((tolerance_scale + 1) * phase.denominator) ** 2
                    self.assertLessEqual(lower, scaled_square)
                    self.assertLessEqual(scaled_square, upper)
