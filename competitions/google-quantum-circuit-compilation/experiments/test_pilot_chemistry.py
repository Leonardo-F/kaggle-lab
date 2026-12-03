"""Exercise the V2.8 ANGLE compiler on synthetic data."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import kickmix as km
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algorithms import chemistry_pilot


class PilotChemistryTests(unittest.TestCase):
    def test_angle_batches_xor_the_previous_batch(self):
        table = np.arange(45).reshape(3, 15)
        first, second, third = chemistry_pilot._angle_deltas(table)
        np.testing.assert_array_equal(first, table[:, :5])
        np.testing.assert_array_equal(second, table[:, :5] ^ table[:, 5:10])
        np.testing.assert_array_equal(third, table[:, 5:10] ^ table[:, 10:])

    def test_paired_lookup_preserves_address_and_xors_dirty_outputs(self):
        rng = np.random.default_rng(6636)
        table = rng.integers(0, 1 << 11, size=(43, 5))
        padded = np.pad(table, ((0, 21), (0, 0)))
        with TemporaryDirectory() as directory:
            file = Path(directory) / 'angle.kmb'
            for inner_bits in (5, 2):
                with self.subTest(inner_bits=inner_bits):
                    circuit = chemistry_pilot._compile_xor_table(table, inner_bits)
                    circuit.to_file(file, format='kmb')
                    circuit = km.Circuit.from_file(file, format='kmb')
                    self.assertLessEqual(circuit.num_qubits, 128)
                    self.assert_oracle(circuit, padded)

    def assert_oracle(self, circuit, table):
        sim = km.Simulator(batch_size=len(table), seed=982)
        sim.use_same_registers_as(circuit)
        registers = circuit.register_data
        selection = registers['selection']
        words = [registers[f'word_{i}'] for i in range(5)]
        workspace_start = len(selection) + sum(len(word) for word in words)
        workspace = km.array([km.q(i) for i in range(workspace_start, circuit.num_qubits)])
        dirty = np.random.default_rng(91).integers(0, 1 << 11, size=table.shape)
        dirty[::2] = 0
        for address, values in enumerate(dirty):
            sim.write_within_shot(selection, address, address)
            for word, value in zip(words, values):
                sim.write_within_shot(word, address, int(value))

        sim.do(circuit)

        for address, expected in enumerate(table ^ dirty):
            self.assertEqual(sim.read_within_shot(selection, address, out=int), address)
            for word, value in zip(words, expected):
                self.assertEqual(sim.read_within_shot(word, address, out=int), int(value))
            self.assertEqual(sim.read_within_shot(workspace, address, out=int), 0)
        self.assertFalse(np.any(sim.read_phase_flipped_across_shots()))

    def test_build_rejects_out_of_range_private_words(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'checkpoint.npz'
            output = Path(directory) / 'dfthcsos'
            words = np.zeros((3976, 75), dtype=np.int64)
            words[-1, -1] = 1 << 11
            np.savez_compressed(
                source,
                tree_edges=np.zeros((75, 2), dtype=np.int64),
                U=np.array([]), W=np.array([]), H2_I=np.array([]),
                H1_I=np.array(0), Hsym_lower=np.array([]), angle_words=words,
            )
            with self.assertRaisesRegex(ValueError, '11-bit'):
                chemistry_pilot.build_pilot(source, output)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
