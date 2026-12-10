"""Check the research ANGLE loaders with synthetic XOR tables."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import kickmix as km
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from algorithms.chemistry_research.loader import build, compile_xor_table


def _encode(values, width):
    return ((values[None, :] >> np.arange(width)[:, None]) & 1).astype(bool)


def assert_xor_table(test, circuit, table, seed):
    """Check all addresses, arbitrary word inputs, workspace and phase."""
    registers = circuit.register_data
    selection = registers['selection']
    words = [registers[f'word_{i}'] for i in range(table.shape[1])]
    size = 1 << len(selection)
    addresses = _encode(np.arange(size, dtype=np.int64), len(selection))
    padded = np.pad(table, ((0, size - len(table)), (0, 0)))
    public = {wire for register in (selection, *words) for wire in register}
    scratch = km.array([km.q(i) for i in range(circuit.num_qubits) if km.q(i) not in public])
    rng = np.random.default_rng(seed)
    sim = km.Simulator(batch_size=size, seed=seed)
    sim.use_same_registers_as(circuit)
    sim.write_across_shots(selection, addresses)
    expected = []
    for i, word in enumerate(words):
        dirty = rng.integers(0, 1 << len(word), size)
        sim.write_across_shots(word, _encode(dirty, len(word)))
        expected.append(_encode(dirty ^ padded[:, i], len(word)))

    sim.do(circuit)
    np.testing.assert_array_equal(sim.read_across_shots(selection), addresses)
    for word, result in zip(words, expected, strict=True):
        np.testing.assert_array_equal(sim.read_across_shots(word), result)
    test.assertFalse(np.any(sim.read_across_shots(scratch)))
    test.assertFalse(np.any(sim.read_phase_flipped_across_shots()))


class ResearchLoaderTests(unittest.TestCase):
    def test_both_bank_layouts_xor_arbitrary_words_in_all_prefixes(self):
        # A partial third prefix and an unused fourth prefix check both the
        # masking of inactive banks and zero padding after the final row.
        table = np.random.default_rng(5874).integers(0, 32, (69, 3))
        for shared_high in (False, True):
            with self.subTest(shared_high=shared_high):
                circuit = compile_xor_table(table, bits=5, low_bits=2, bank_bits=3,
                                            shared_high=shared_high)
                self.assertLessEqual(circuit.num_qubits, 128)
                assert_xor_table(self, circuit, table, seed=677)
                assert_xor_table(self, circuit, table, seed=1099)

    def test_build_serializes_each_batch_delta_and_omits_checkpoint_words(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root / 'checkpoint.npz'
            output = root / 'trial' / 'dfthcsos'
            words = np.zeros((3976, 75), dtype=np.int64)
            words[[0, 1, 1023, 1024, 3975], :6] = (14, 11, 7, 31, 123, 1024)
            words[3975, -3:] = (2000, 14, 25)
            arrays = self.checkpoint_arrays()
            np.savez_compressed(checkpoint, **arrays, angle_words=words)

            build(checkpoint, output)

            self.assertEqual({p.name for p in output.iterdir()},
                             {'submission.npz', *(f'angle_k_{i}.kmb' for i in range(25))})
            with np.load(output / 'submission.npz', allow_pickle=False) as archive:
                self.assertEqual(list(archive.files), list(arrays))
                for key, value in arrays.items():
                    np.testing.assert_array_equal(archive[key], value)
            for i, expected in (
                (0, words[:, :3]),
                (1, words[:, :3] ^ words[:, 3:6]),
                (24, words[:, -6:-3] ^ words[:, -3:]),
            ):
                with self.subTest(batch=i):
                    circuit = km.Circuit.from_file(output / f'angle_k_{i}.kmb', format='kmb')
                    assert_xor_table(self, circuit, expected, seed=991)

    def test_build_rejects_an_invalid_word_without_creating_an_output(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root / 'checkpoint.npz'
            output = root / 'dfthcsos'
            words = np.zeros((3976, 75), dtype=np.int64)
            words[-1, -1] = 1 << 11
            np.savez_compressed(checkpoint, **self.checkpoint_arrays(), angle_words=words)
            with self.assertRaisesRegex(ValueError, '11-bit'):
                build(checkpoint, output)
            self.assertFalse(output.exists())

    @staticmethod
    def checkpoint_arrays():
        return {
            'tree_edges': np.zeros((75, 2), dtype=np.int64),
            'U': np.array([0.5]),
            'W': np.array([0.25]),
            'H2_I': np.array([2.5]),
            'H1_I': np.array(3.5),
            'Hsym_lower': np.array([1.25]),
        }
