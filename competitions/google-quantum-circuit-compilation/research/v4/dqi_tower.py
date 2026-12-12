"""Rebuild the Pilot DQI circuit with lower-rank exact field multipliers."""
from __future__ import annotations

import argparse
from functools import cache
import json
from pathlib import Path
import sys
from unittest.mock import patch

import kickmix as km

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from algorithms.dqi import arithmetic, circuit, field, schur


def coordinates(basis):
    pivots = {}
    for i, value in enumerate(basis):
        mask = 1 << i
        while value:
            pivot = value.bit_length() - 1
            if pivot not in pivots:
                pivots[pivot] = value, mask
                break
            other, label = pivots[pivot]
            value ^= other
            mask ^= label
        else:
            raise ValueError('Dependent field basis')

    def convert(value):
        mask = 0
        while value:
            other, label = pivots[value.bit_length() - 1]
            value ^= other
            mask ^= label
        return mask

    return convert


def powers(multiply, root, count):
    result = [1]
    for _ in range(count - 1):
        result.append(multiply(result[-1], root))
    return result


def gf8_products():
    root = field.power(2, field.ORDER // 7)
    basis = powers(field.mul, root, 3)
    for i, a in enumerate(basis):
        output = field.xor_all(field.mul(a, b) for b in basis)
        yield 1 << i, output
        for j in range(i):
            yield (1 << i) | (1 << j), field.mul(a, basis[j])


def tensor(subfield, terms, size, root, multiply):
    width = len(subfield)
    root_powers = powers(multiply, root, 2 * size - 1)
    basis = [multiply(a, p) for p in root_powers[:size] for a in subfield]
    convert = coordinates(basis)
    n = width * size
    points = sorted({field.linear(mask, subfield) for mask in range(1 << width)})[:2*size-2]
    matrix = [powers(field.mul, point, 2*size-1) for point in points]
    matrix.append([0] * (2*size-2) + [1])
    subfield_coords = coordinates(subfield)

    def evaluate(value, row):
        coeffs = convert(value)
        return field.xor_all(field.mul(field.linear(coeffs >> (width * i), subfield), row[i])
                             for i in range(size))

    result = []
    for j, row in enumerate(matrix):
        column = field._solve(matrix, [int(i == j) for i in range(len(matrix))])
        factor = field.xor_all(multiply(a, p) for a, p in zip(column, root_powers))
        weights = [0] * (size-1) + [1] if j == len(points) else row
        images = [subfield_coords(evaluate(1 << i, weights)) for i in range(n)]
        for mask, output in terms:
            combination = sum(((mask & image).bit_count() & 1) << i for i, image in enumerate(images))
            result.append((combination, combination, multiply(factor, output)))
    return result


@cache
def products(width):
    if width == 12:
        basis = powers(field.mul, field.power(2, field.ORDER // 7), 3)
        return tensor(basis, tuple(gf8_products()), 4, 2, field.mul)
    if width == 24:
        terms = tuple((a, product) for a, _, product in field.PRODUCTS4)
        return tensor(field.BASIS4, terms, 6, 2 | (1 << 12), field.extension_mul)
    raise ValueError(f'Unsupported field width {width}')


def certify(width, multiply):
    terms = products(width)
    for i in range(width):
        for j in range(width):
            observed = field.xor_all(word for a, b, word in terms if (a >> i & b >> j) & 1)
            if observed != multiply(1 << i, 1 << j):
                raise ValueError(f'Bilinear tensor failed on basis pair {(i, j)}')
    return dict(width=width, terms=len(terms), basis_pairs=width**2)


def bit_indices(value):
    return [i for i in range(value.bit_length()) if value >> i & 1]


def transition(previous, current):
    old_mask, old_pivot = previous
    new_mask, new_pivot = current
    if old_pivot == new_pivot:
        return (old_mask ^ new_mask).bit_count()
    return old_mask.bit_count() + new_mask.bit_count() - bool(old_mask) - bool(new_mask)


def schedule(terms, width):
    gates = arithmetic.GateList()
    previous = [(0, -1), (0, -1)]
    pending = {(a, word) for a, b, word in terms if a == b and word}
    if len(pending) != len(terms):
        raise ValueError('Expected distinct, symmetric rank-one field terms')

    def update(old, new, blocks):
        old_mask, old_pivot = old
        new_mask, new_pivot = new
        toggles = ([(old_mask ^ new_mask, old_pivot)] if old_pivot == new_pivot
                   else [old, new])
        for mask, pivot in toggles:
            for bit in bit_indices(mask):
                if bit != pivot:
                    for block in blocks:
                        controls = (pivot, bit) if block == 2 else (bit, pivot)
                        gates.cx(block * width + controls[0], block * width + controls[1])

    while pending:
        _, a, output, pivot, out_pivot = min(
            (2 * transition(previous[0], (a, pivot)) + transition(previous[1], (output, out_pivot)),
             a, output, pivot, out_pivot)
            for a, output in pending for pivot in bit_indices(a) for out_pivot in bit_indices(output)
        )
        pending.remove((a, output))
        current = [(a, pivot), (output, out_pivot)]
        update(previous[0], current[0], (0, 1))
        update(previous[1], current[1], (2,))
        gates.ccx(pivot, width+pivot, 2*width+out_pivot)
        previous = current
    update(previous[0], (0, -1), (0, 1))
    update(previous[1], (0, -1), (2,))
    return gates


@cache
def scheduled(width):
    return schedule(products(width), width)


def multiply_add(builder, left, right, target):
    scheduled(12).emit(builder, [*left, *right, *target])


def extension_multiply_add(builder, left, right, target):
    scheduled(24).emit(builder, [*left, *right, *target])


def gate_audit(width, multiply):
    certificate = certify(width, multiply)
    gates = scheduled(width)
    n = 1 << width
    mask = n - 1
    import numpy as np
    rng = np.random.default_rng(20261212 + width)
    values = rng.integers(n, size=(3, 4096))
    bits = ((values[:, None, :] >> np.arange(width)[None, :, None]) & 1).reshape(3*width, -1).astype(bool)
    builder = km.CircuitBuilder()
    wires = builder.create_quantum_register(3*width, 'input')
    gates.emit(builder, wires)
    built = builder.finish_circuit()
    sim = km.Simulator(batch_size=values.shape[1], seed=0)
    sim.use_same_registers_as(built)
    sim.write_across_shots(wires, bits)
    sim.do(built)
    read = sim.read_across_shots(wires).reshape(3, width, -1)
    observed = (read * (1 << np.arange(width)[None, :, None])).sum(axis=1)
    expected = values.copy()
    expected[2] ^= np.array([multiply(int(a) & mask, int(b) & mask) for a, b in zip(values[0], values[1])])
    if not np.array_equal(observed, expected):
        raise ValueError('Emitted multiplier differs from its exact field tensor')
    return dict(**certificate, dirty_target_shots=values.shape[1],
                ccx=sum(len(op) == 3 for op in gates.ops), cx=sum(len(op) == 2 for op in gates.ops))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.report.exists() or (args.build is not None and args.build.exists()):
        parser.error('Use fresh output paths')
    report = [gate_audit(12, field.mul), gate_audit(24, field.extension_mul)]
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report), flush=True)
    if args.build is not None:
        # Patch the two call sites only in this experimental build process.
        with (patch.object(arithmetic, 'multiply_add', multiply_add),
              patch.multiple(schur, multiply_add=multiply_add,
                             extension_multiply_add=extension_multiply_add)):
            circuit.build_pilot(args.build)


if __name__ == '__main__':
    main()
