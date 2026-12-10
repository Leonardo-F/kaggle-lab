"""Use synthetic Kickmix circuits to check splitting and resumable DQI replay."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import kickmix as km
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _circuit():
    registers = """APPEND_TO_REGISTER q0 r0
APPEND_TO_REGISTER q1 r0
APPEND_TO_REGISTER q2 r0
REGISTER r0 "S0"
APPEND_TO_REGISTER b0 r1
REGISTER r1 "E0"
"""
    body = """CCX q0 q1 q2
HMR q2 b1
CZ q0 q1 if b1
PUSH_CONDITION if b0
X q0
PUSH_CONDITION if b1
CCX q0 q1 q2
HMR q2 b2
CZ q0 q1 if b2
POP_CONDITION
X q0
POP_CONDITION
BIT_STORE0 b1
"""
    return km.Circuit(registers + body * 10)


class PacketTests(unittest.TestCase):
    def test_condition_safe_partition_preserves_every_simulated_output(self):
        from benchmarking.packets import split, verify_equivalence

        circuit = _circuit()
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, packet_directory = root / "source.kmb", root / "packets"
            circuit.to_file(source, format="kmb")
            manifest = split(source, packet_directory, chunk_ops=9)
            self.assertEqual(manifest, verify_equivalence(source, packet_directory))
            self.assertGreater(len(manifest["chunks"]), 1)
            self.assertLess(manifest["chunks"][0]["end"], 9)
            parts = [km.Circuit.from_file(packet_directory / item["path"]) for item in manifest["chunks"]]

        shots = 256
        q = [km.q(i) for i in range(circuit.num_qubits)]
        bits = [km.b(i) for i in range(circuit.num_bits)]
        rng = np.random.default_rng(42)
        quantum_input = rng.integers(0, 2, size=(len(q), shots)).astype(bool)
        bit_input = rng.integers(0, 2, size=(1, shots)).astype(bool)
        for seed in range(4):
            full, split_sim = (km.Simulator(batch_size=shots, seed=seed, counting_operations=True) for _ in range(2))
            for simulator in (full, split_sim):
                simulator.use_same_registers_as(circuit)
                simulator.write_across_shots(q, quantum_input)
                simulator.write_across_shots([bits[0]], bit_input)
            full.do(circuit)
            for part in parts:
                split_sim.do(part)
            for wires in (q, bits):
                np.testing.assert_array_equal(full.read_across_shots(wires), split_sim.read_across_shots(wires))
            np.testing.assert_array_equal(full.read_phase_flipped_across_shots(), split_sim.read_phase_flipped_across_shots())
            self.assertEqual(dict(full.operation_statistics()), dict(split_sim.operation_statistics()))

    def test_packet_equivalence_detects_a_valid_same_size_gate_edit(self):
        from benchmarking.packets import split, verify_equivalence

        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, packet_directory = root / "source.kmb", root / "packets"
            _circuit().to_file(source, format="kmb")
            manifest = split(source, packet_directory, chunk_ops=40)
            path = packet_directory / manifest["chunks"][0]["path"]
            part = km.Circuit.from_file(path)
            changed = km.Circuit(str(part).replace("CCX ", "CCZ ", 1))
            self.assertEqual(len(part), len(changed))
            self.assertNotEqual(part, changed)
            changed.to_file(path, format="kmb")
            with self.assertRaisesRegex(ValueError, "packet stream"):
                verify_equivalence(source, packet_directory)

    def test_split_with_no_safe_cut_leaves_no_packet_directory(self):
        from benchmarking.packets import split

        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, packet_directory = root / "source.kmb", root / "packets"
            km.Circuit("PUSH_CONDITION if b0\nX q0\nPOP_CONDITION\n").to_file(source, format="kmb")
            with self.assertRaisesRegex(ValueError, "condition"):
                split(source, packet_directory, chunk_ops=1)
            self.assertFalse(packet_directory.exists())


class DqiCheckpointTests(unittest.TestCase):
    def test_resume_replays_only_unrecorded_batches(self):
        from benchmarking.dqi import _checkpoint

        config = {"salt": "", "batch_size": 256}
        tasks = [(0, 23, 64), (256, 75, 69)]
        result = (0, 0, 256, {"CCX": 256})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.jsonl"
            with _checkpoint(path, config, tasks) as (completed, record):
                self.assertFalse(completed)
                record(tasks[0], result)
            with path.open("ab") as output:
                output.write(b'{"task":[256')
            with _checkpoint(path, config, tasks) as (completed, record):
                self.assertEqual(list(completed), [0])
                record(tasks[1], result)
            with _checkpoint(path, config, tasks) as (completed, _):
                self.assertEqual(sorted(completed), [0, 256])

    def test_resume_rejects_a_toffoli_total_inconsistent_with_gate_counts(self):
        from benchmarking.dqi import _checkpoint

        config = {"salt": "", "batch_size": 256}
        task = (0, 23, 64)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.jsonl"
            with _checkpoint(path, config, [task]) as (_, record):
                record(task, (0, 0, 11, {"CCX": 1, "CCZ": 4, "CSWAP": 6}))
            header, line = path.read_text().splitlines()
            edited = json.loads(line)
            edited["result"][2] -= 1
            path.write_text(header + "\n" + json.dumps(edited) + "\n")
            with self.assertRaisesRegex(ValueError, "Toffoli"):
                with _checkpoint(path, config, [task]):
                    pass

    def test_resume_fails_for_a_different_seed_configuration(self):
        from benchmarking.dqi import _checkpoint

        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.jsonl"
            with _checkpoint(path, {"salt": ""}, [(0, 2, 3)]):
                pass
            contents = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "configuration"):
                with _checkpoint(path, {"salt": "different"}, [(0, 5, 7)]):
                    pass
            self.assertEqual(path.read_bytes(), contents)


if __name__ == "__main__":
    unittest.main()
