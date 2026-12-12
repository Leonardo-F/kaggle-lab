"""Synthesize and verify exact ANGLE XOR oracles in a Boolean monomial basis."""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import time

import kickmix as km
import numpy as np
from phase_audit import sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from algorithms.chemistry_pilot import _basis_coordinates, _xor_prefix_match

Q_LIMIT = 128


def set_bits(value):
    while value:
        bit = value & -value
        yield bit.bit_length() - 1
        value ^= bit


@lru_cache
def mobius_masks(bits):
    return tuple(
        (1 << level, sum(1 << i for i in range(1 << bits) if not (i >> level) & 1))
        for level in range(bits)
    )


def anf(table, bits):
    """Convert a truth vector into its algebraic normal form over GF(2)."""
    for shift, mask in mobius_masks(bits):
        table ^= (table & mask) << shift
    return table


def linear_mask(builder, basis, mask, target):
    for bit in set_bits(mask):
        if basis[bit] is None:
            builder.x(target)
        else:
            builder.cx(basis[bit], target)


def bank(builder, address, enable):
    """A monomial basis uses input singletons directly when there is no prefix."""
    basis = [enable]
    products = []
    for mask in range(1, 1 << len(address)):
        bit = mask & -mask
        wire = address[bit.bit_length() - 1]
        if mask == bit and enable is None:
            basis.append(wire)
        else:
            parent = basis[mask ^ bit]
            target = builder.alloc_qubits(1)[0]
            builder.init_and(parent, wire, target)
            basis.append(target)
            products.append((parent, wire, target))
    return basis, products


def clear_bank(builder, products):
    for parent, wire, target in reversed(products):
        builder.del_and(parent, wire, target)
        builder.free([target])


def arguments_for(width, input_bits):
    for global_bits in range(1, input_bits):
        for local_bits in range(1, input_bits - global_bits + 1):
            prefix_bits = input_bits - global_bits - local_bits
            if prefix_bits > 3 or max(global_bits, local_bits) > 6:
                continue
            global_scratch = (1 << global_bits) - 1 - global_bits
            local_scratch = ((1 << local_bits) if prefix_bits
                             else (1 << local_bits) - 1 - local_bits)
            peak = input_bits + width + 2 + global_scratch + local_scratch
            if peak <= Q_LIMIT:
                yield global_bits, local_bits


def bitplanes(delta, word_bits, global_bits, local_bits, swap):
    input_bits = (len(delta) - 1).bit_length()
    outputs = delta.shape[1] * word_bits
    normalized = np.zeros((1 << input_bits, delta.shape[1]), dtype=np.uint64)
    normalized[:len(delta)] = delta
    global_size, local_size = 1 << global_bits, 1 << local_bits
    if swap:
        normalized = normalized.reshape(-1, local_size, global_size, delta.shape[1])
    else:
        normalized = normalized.reshape(-1, global_size, local_size, delta.shape[1])
        normalized = normalized.transpose(0, 2, 1, 3)
    planes = (normalized[..., None] >> np.arange(word_bits, dtype=np.uint64)) & 1
    planes = planes.reshape(-1, local_size, global_size, outputs)
    packed = np.packbits(planes, axis=2, bitorder='little')
    for block in packed:
        yield [
            [int.from_bytes(block[local, :, bit].tobytes(), 'little')
             for local in range(local_size)]
            for bit in range(outputs)
        ]


def split_column(columns, global_bits, local_bits, prefixed):
    global_full = (1 << (1 << global_bits)) - 1
    local_only = sum((column & 1) << i for i, column in enumerate(columns))
    columns = [column ^ (global_full if column & 1 else 0) for column in columns]
    global_only = 0 if prefixed else columns[0]
    basis, coordinates = _basis_coordinates(column ^ global_only for column in columns)
    terms = [(a, sum(((coord >> i) & 1) << j for j, coord in enumerate(coordinates)))
             for i, a in enumerate(basis)]
    # Pair two rank-one terms into one product of mixed linear forms.
    # The unwanted same-bank terms are products of Boolean functions of
    # just one bank, so they are synthesized by XOR through its full basis.
    for (a, b), (c, d) in zip(terms[::2], terms[1::2]):
        global_only ^= a & c
        local_only ^= b & d
    return terms, global_only, local_only


def plan(delta, word_bits, global_bits, local_bits, swap):
    input_bits = (len(delta) - 1).bit_length()
    prefix_bits = input_bits - global_bits - local_bits
    blocks = [
        [split_column(columns, global_bits, local_bits, prefix_bits > 0) for columns in block]
        for block in bitplanes(delta, word_bits, global_bits, local_bits, swap)
    ]
    gates = (1 << global_bits) - global_bits - 1
    local_gates = ((1 << local_bits) - 1 + 2 * max(0, prefix_bits - 1)
                   if prefix_bits else (1 << local_bits) - local_bits - 1)
    gates += sum(local_gates + sum((len(terms) + 1) // 2 for terms, _, _ in block)
                 for block in blocks if any(terms or x or y for terms, x, y in block))
    return gates, blocks


def compile_plan(delta, word_bits, global_bits, local_bits, swap, blocks):
    input_bits = (len(delta) - 1).bit_length()
    builder = km.CircuitBuilder()
    address = builder.create_quantum_register(input_bits, 'selection')
    outputs = [q for i in range(delta.shape[1])
               for q in builder.create_quantum_register(word_bits, f'word_{i}')]
    end = global_bits + local_bits
    global_addr = address[:global_bits] if swap else address[local_bits:end]
    local_addr = address[global_bits:end] if swap else address[:local_bits]
    prefix = address[end:]
    global_bank, global_products = bank(builder, global_addr, None)
    left, right = temporary = builder.alloc_qubits(2)
    for index, block in enumerate(blocks):
        if all(not (terms or x or y) for terms, x, y in block):
            continue
        enable = builder.alloc_qubits(1)[0] if len(prefix) else None
        if enable is not None:
            _xor_prefix_match(builder, prefix, index, enable)
        local_bank, local_products = bank(builder, local_addr, enable)
        for target, (terms, global_only, local_only) in zip(outputs, block):
            for j in range(0, len(terms), 2):
                a, b = terms[j]
                if j + 1 < len(terms):
                    c, d = terms[j + 1]
                else:
                    c, d = 0, 0
                loads = (
                    (global_bank, anf(a, global_bits), left),
                    (local_bank, anf(d, local_bits), left),
                    (global_bank, anf(c, global_bits), right),
                    (local_bank, anf(b, local_bits), right),
                )
                for wires, mask, wire in loads:
                    linear_mask(builder, wires, mask, wire)
                builder.ccx(left, right, target)
                for wires, mask, wire in reversed(loads):
                    linear_mask(builder, wires, mask, wire)
            linear_mask(builder, global_bank, anf(global_only, global_bits), target)
            linear_mask(builder, local_bank, anf(local_only, local_bits), target)
        clear_bank(builder, local_products)
        if enable is not None:
            _xor_prefix_match(builder, prefix, index, enable)
            builder.free([enable])
    builder.free(temporary)
    clear_bank(builder, global_products)
    circuit = builder.finish_circuit()
    return circuit


def deltas(words, batch):
    pad = -words.shape[1] % batch
    padded = np.pad(words.astype(np.uint64), ((0, 0), (0, pad)))
    batches = padded.reshape(len(words), -1, batch).transpose(1, 0, 2)
    result = batches.copy()
    result[1:] ^= batches[:-1]
    return result


def verify(circuit, delta, word_bits, shots, seed, *, padded=False, reachable=None):
    registers = circuit.register_data
    address = list(registers['selection'])
    targets = [q for j in range(delta.shape[1]) for q in registers[f'word_{j}']]
    rest = [km.q(i) for i in range(circuit.num_qubits) if km.q(i) not in address + targets]
    scope = (1 << len(address)) if padded else len(delta)
    delta_pad = np.zeros((scope, delta.shape[1]), dtype=np.uint64)
    delta_pad[:len(delta)] = delta
    generator = np.random.default_rng(seed)
    width = len(targets)
    if width != word_bits * delta.shape[1]:
        raise ValueError('ANGLE register widths do not match the manifest')
    moves = np.arange(word_bits, dtype=np.uint64)
    errors = 0
    phase_histogram = circuit.operation_statistics().z_pow_clifford_hierarchy_counts
    if phase_histogram:
        raise ValueError('This audit accepts ANGLE gates with integral half-turn phases only')
    for first in range(0, scope, 512):
        indices = np.tile(np.arange(first, min(first + 512, scope), dtype=np.uint64), shots)
        inputs = ((indices >> np.arange(len(address), dtype=np.uint64)[:, None]) & 1).astype(bool)
        state = (generator.integers(1 << word_bits, size=(len(indices), delta.shape[1]), dtype=np.uint64)
                 if reachable is None else reachable[indices])
        output = ((state ^ delta_pad[indices])[..., None] >> moves) & 1
        output = output.reshape(len(indices), width).T
        sim = km.Simulator(batch_size=len(indices), seed=seed+first, counting_operations=False)
        sim.use_same_registers_as(circuit)
        sim.write_across_shots(address, inputs)
        sim.write_across_shots(targets, ((state[..., None] >> moves) & 1).reshape(len(indices), width).T.astype(bool))
        sim.do(circuit)
        failed = (sim.read_across_shots(address) != inputs).any(axis=0)
        failed |= (sim.read_across_shots(targets) != output).any(axis=0)
        failed |= np.asarray(sim.read_phase_flipped_across_shots(), dtype=bool)
        if rest:
            failed |= sim.read_across_shots(rest).any(axis=0)
        errors += int(failed.sum())
    return dict(shots=scope*shots, failures=errors)


def measure(path, bits, batch, shots, seed, words, *, padded=False, reachable_only=False):
    folder = sorted(path.glob('angle_k_*.km[bx]'), key=lambda p: int(re.search(r'_(\d+)\.', p.name)[1]))
    expected = deltas(words, batch)
    if len(folder) != len(expected):
        raise ValueError('ANGLE circuit count does not match the angle words')
    records = []
    reachable = np.zeros_like(expected[0]) if reachable_only else None
    for k, (file, delta) in enumerate(zip(folder, expected)):
        circuit = km.Circuit.from_file(file)
        records.append(dict(k=k, qubits=circuit.num_qubits, sha256=sha256(file),
                            toffoli=circuit.operation_statistics().num_toffoli_like,
                            **verify(circuit, delta, bits, shots, seed+k, padded=padded, reachable=reachable)))
        if reachable_only:
            reachable ^= delta
    return records


def optimize(words, bits, batch, output, seed, trials, factorization):
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ValueError('Output directory already exists')
    input_bits = (len(words) - 1).bit_length()
    geometries = list(arguments_for(bits * batch, input_bits))
    if not geometries:
        raise ValueError('No admissible bank geometry')
    records = []
    with TemporaryDirectory(prefix='.angle-research-', dir=output.parent) as temporary:
        stage = Path(temporary)
        for k, delta in enumerate(deltas(words, batch)):
            choices = []
            for global_bits, local_bits in geometries:
                for swap in (False, True):
                    gates, blocks = plan(delta, bits, global_bits, local_bits, swap)
                    choices.append((gates, global_bits, local_bits, swap, blocks))
            candidates = []
            for predicted, g, low, swap, blocks in sorted(choices, key=lambda x: x[:4])[:trials]:
                circuit = compile_plan(delta, bits, g, low, swap, blocks)
                assert circuit.num_qubits <= Q_LIMIT
                gates = circuit.operation_statistics().num_toffoli_like
                if gates != predicted:
                    raise ValueError(f'ANGLE gate estimate {predicted} differs from emitted count {gates}')
                candidates.append((gates, circuit.num_qubits, g, low, swap, circuit))
            gates, qubits, g, low, swap, circuit = min(candidates, key=lambda c: c[:5])
            file = stage / f'angle_k_{k}.kmb'
            circuit.to_file(file, format='kmb')
            result = verify(km.Circuit.from_file(file), delta, bits, 4, seed+k, padded=True)
            if result['failures']:
                raise ValueError(f'ANGLE batch {k} failed the independent XOR audit')
            row = dict(k=k, toffoli=gates, qubits=qubits, high_bits=g, low_bits=low,
                       high_first=swap, sha256=sha256(file), choices=len(choices), **result)
            records.append(row)
            print(json.dumps(row), flush=True)
        np.savez_compressed(stage / 'submission.npz', **factorization)
        stage.replace(output)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--bits', type=int, required=True)
    parser.add_argument('--batch', type=int, required=True)
    parser.add_argument('--seed', type=int, default=20261212)
    parser.add_argument('--shots', type=int, default=4)
    parser.add_argument('--trials', type=int, default=3)
    parser.add_argument('--reachable-only', action='store_true',
                        help='Audit the forward live words of an existing ANGLE family')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--baseline', type=Path)
    group.add_argument('--build', type=Path)
    group.add_argument('--screen', action='store_true')
    args = parser.parse_args()
    if min(args.batch, args.bits, args.shots, args.trials) < 1 or args.report.exists():
        parser.error('Require positive sizes and a fresh report path')
    if args.reachable_only and not args.baseline:
        parser.error('--reachable-only applies to --baseline')
    with np.load(args.checkpoint, allow_pickle=False) as archive:
        words = archive['angle_words']
        factorization = {k: archive[k] for k in ('U', 'W', 'H2_I', 'H1_I', 'Hsym_lower', 'tree_edges')}
    if words.ndim != 2 or words.dtype.kind not in 'ui' or len(words) < 2:
        parser.error('Expected an integer matrix of angle words')
    if words.min() < 0 or words.max() >= 1 << args.bits:
        parser.error('Angle words outside the requested precision')
    start = time.monotonic()
    if args.screen:
        width = (len(words)-1).bit_length()
        records = []
        for k, delta in enumerate(deltas(words, args.batch)):
            count, high_bits, low_bits, swap = min(
                (plan(delta, args.bits, g, l, swap)[0], g, l, swap)
                for g, l in arguments_for(args.bits*args.batch, width) for swap in (False, True)
            )
            records.append(dict(k=k, toffoli=count, high_bits=high_bits, low_bits=low_bits, high_first=swap))
    elif args.baseline:
        records = measure(args.baseline, args.bits, args.batch, args.shots, args.seed, words,
                          reachable_only=args.reachable_only)
    else:
        records = optimize(words, args.bits, args.batch, args.build, args.seed, args.trials, factorization)
    report = dict(checkpoint_sha256=sha256(args.checkpoint), bits=args.bits, batch=args.batch,
                  seed=args.seed, mode='screen' if args.screen else 'baseline' if args.baseline else 'build',
                  reachable_only=args.reachable_only,
                  seconds=time.monotonic()-start,
                  toffoli_per_pass=sum(row['toffoli'] for row in records),
                  peak_angle_qubits=max((row.get('qubits', 0) for row in records), default=0),
                  shots=sum(row.get('shots', 0) for row in records),
                  failures=sum(row.get('failures', 0) for row in records), circuits=records)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'circuits'}))
    return int(report['failures'] != 0)


if __name__ == '__main__':
    raise SystemExit(main())
