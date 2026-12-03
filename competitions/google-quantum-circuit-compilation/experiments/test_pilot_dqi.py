"""Replay DQI Pilot primitives and exercise native staged KMB export."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import kickmix as km

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class PilotDqiTests(unittest.TestCase):
    def test_multiplier_xors_a_field_product_into_an_existing_word(self):
        from algorithms.dqi.arithmetic import multiply_add

        builder = km.CircuitBuilder()
        left, right, target = (
            builder.create_quantum_register(12, name) for name in ("left", "right", "target")
        )
        multiply_add(builder, left, right, target)
        circuit = builder.finish_circuit()
        pairs = [(1 << i, 1 << j) for i in range(12) for j in range(12)]
        simulator = km.Simulator(batch_size=len(pairs))
        simulator.use_same_registers_as(circuit)
        field = km.GF2Field(12)
        for shot, (a, b) in enumerate(pairs):
            simulator.write_within_shot("left", shot, a)
            simulator.write_within_shot("right", shot, b)
            simulator.write_within_shot("target", shot, 0x537)
        simulator.do(circuit)
        for shot, (a, b) in enumerate(pairs):
            self.assertEqual(simulator.read_within_shot("left", shot, out=int), a)
            self.assertEqual(simulator.read_within_shot("right", shot, out=int), b)
            self.assertEqual(
                simulator.read_within_shot("target", shot, out=int), 0x537 ^ field.mul(a, b)
            )
        self.assertEqual(circuit.num_qubits, 36)
        self.assertEqual(circuit.operation_statistics().num_toffoli_like, 45)

    def test_root_readout_applies_mask_phase_without_altering_inputs(self):
        from algorithms.dqi.readout import phase_at_root

        builder = km.CircuitBuilder()
        n, d, derivative = (
            builder.create_quantum_register(12, name) for name in ("n", "d", "derivative")
        )
        mask = builder.create_classical_register(12, "mask")
        phase_at_root(builder, n, d, derivative, mask, factor=3)
        circuit = builder.finish_circuit()
        # Root, nonroot, zero derivative and a mask orthogonal to the symbol.
        cases = [(5, 0, 7, 4), (5, 17, 7, 4), (5, 0, 0, 3), (5, 0, 7, 1)]
        field = km.GF2Field(12)
        for seed in (97, 317):
            simulator = km.Simulator(batch_size=len(cases), seed=seed)
            simulator.use_same_registers_as(circuit)
            for shot, case in enumerate(cases):
                for name, value in zip(("n", "d", "derivative", "mask"), case):
                    simulator.write_within_shot(name, shot, value)
            simulator.do(circuit)
            phases = simulator.read_phase_flipped_across_shots()
            quantum_wires = [km.q(i) for i in range(circuit.num_qubits)]
            for shot, (n_value, d_value, derivative_value, mask_value) in enumerate(cases):
                value = 0
                if not d_value and derivative_value:
                    value = field.mul(field.div(n_value, derivative_value), 3)
                self.assertEqual(bool(phases[shot]), bool((value & mask_value).bit_count() & 1))
                self.assertEqual(
                    simulator.read_within_shot(quantum_wires, shot, out=int),
                    n_value | (d_value << 12) | (derivative_value << 24),
                )
                self.assertEqual(simulator.read_within_shot("mask", shot, out=int), mask_value)
        self.assertEqual(circuit.operation_statistics().num_toffoli_like, 110)

    def test_stage_export_preserves_named_registers_and_gate_order(self):
        from algorithms.dqi.circuit import write_staged_kmb

        before = km.CircuitBuilder()
        after = km.CircuitBuilder()
        for builder in (before, after):
            syndrome = builder.create_quantum_register(2, "S0")
            mask = builder.create_classical_register(1, "E0")
            if builder is before:
                builder.x(syndrome[0])
            else:
                builder.push_condition(mask[0])
                builder.cz(*syndrome)
                builder.pop_condition()
        first, second = before.finish_circuit(), after.finish_circuit()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "dqi.kmb"
            write_staged_kmb(iter((first, second)), path)
            self.assertEqual(km.Circuit.from_file(path, format="kmb"), first + second)

    def test_stage_export_rejects_a_changed_register_layout(self):
        from algorithms.dqi.circuit import write_staged_kmb

        before = km.CircuitBuilder()
        after = km.CircuitBuilder()
        before.x(before.create_quantum_register(1, "S0")[0])
        after.x(after.create_quantum_register(1, "S0")[0])
        after.create_classical_register(1, "extra")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "dqi.kmb"
            path.write_bytes(b"prior file")
            stages = [before.finish_circuit(), after.finish_circuit()]
            with self.assertRaisesRegex(ValueError, "register layout"):
                write_staged_kmb(iter(stages), path)
            self.assertEqual(path.read_bytes(), b"prior file")


if __name__ == "__main__":
    unittest.main()
