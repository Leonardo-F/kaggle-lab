"""Prototype scalar readout after half-degree Forney inverse precomputation."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

import kickmix as km
import numpy as np

from phase_audit import sha256
from dqi_audit import planes
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from algorithms.dqi import arithmetic, field
from algorithms.dqi.circuit import write_staged_kmb
from experiments.dqi_batch_reference import key_equation, syndromes

WIDTH, RADIUS, ORDER = field.DEGREE, field.RADIUS, field.ORDER
CHUNK = 64


def trim(poly):
    while poly and not poly[-1]:
        poly.pop()
    return poly


def add(left, right):
    output = list(left) + [0] * max(0, len(right) - len(left))
    for i, value in enumerate(right):
        output[i] ^= value
    return trim(output)


def product(left, right):
    if not left or not right:
        return []
    result = [0] * (len(left) + len(right) - 1)
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            result[i+j] ^= field.mul(a, b)
    return trim(result)


def divide(numerator, denominator):
    if not denominator:
        raise ZeroDivisionError('Zero polynomial')
    residual = list(numerator)
    quotient = [0] * max(0, len(residual) - len(denominator) + 1)
    inv = field.inv(denominator[-1])
    while len(residual) >= len(denominator):
        shift = len(residual) - len(denominator)
        scale = field.mul(residual[-1], inv)
        quotient[shift] = scale
        for i, value in enumerate(denominator):
            residual[shift+i] ^= field.mul(value, scale)
        trim(residual)
    return trim(quotient), residual


def preimage(locator, evaluator):
    """Return R with R(x) = evaluator(x) / locator'(x) at each locator root."""
    if len(locator) == 1:
        return []
    square_root = lambda x: field.power(x, 1 << (WIDTH-1))
    a = trim([square_root(x) for x in locator[::2]])
    b = trim([square_root(x) for x in locator[1::2]])
    # Locator = A^2 + x B^2. At a root, A = sqrt(x) B.
    u, v, next_u, next_v = [1], [], [], [1]
    while b:
        q, rem = divide(a, b)
        a, b = b, rem
        u, v, next_u, next_v = (next_u, next_v, add(u, product(q, next_u)),
                                 add(v, product(q, next_v)))
    if len(a) != 1:
        raise ValueError('Repeated-root locator')
    scale = field.inv(a[0])
    u, v = ([field.mul(x, scale) for x in poly] for poly in (u, v))
    # (sqrt(x) U + V)^2 = x U^2 + V^2 = 1 / B^2 at a root.
    j = [0] * max(2*len(u), 2*len(v)-1)
    for k, coefficient in enumerate(u):
        j[2*k+1] = field.mul(coefficient, coefficient)
    for k, coefficient in enumerate(v):
        j[2*k] = field.mul(coefficient, coefficient)
    return divide(product(trim(j), evaluator), locator)[1]


@contextmanager
def root_indicator(builder, denominator, scratch):
    builder.x(denominator)
    builder.init_and(denominator[0], denominator[1], scratch[0])
    for i in range(2, WIDTH):
        builder.init_and(scratch[i-2], denominator[i], scratch[i-1])
    yield scratch[-1]
    for i in reversed(range(2, WIDTH)):
        builder.del_and(scratch[i-2], denominator[i], scratch[i-1])
    builder.del_and(denominator[0], denominator[1], scratch[0])
    builder.x(denominator)


def family():
    updates = [arithmetic.linear_ops(tuple(field.constant_columns(field.POWERS[-i])))
               for i in range(1, RADIUS+1)]
    for first in range(0, ORDER, CHUNK):
        builder = km.CircuitBuilder()
        locator = [builder.create_quantum_register(WIDTH, f'L{i}') for i in range(RADIUS+1)]
        image = [builder.create_quantum_register(WIDTH, f'P{i}') for i in range(RADIUS)]
        masks = [builder.create_classical_register(WIDTH, f'E{i}') for i in range(ORDER)]
        scratch = builder.alloc_qubits(WIDTH-1)
        parity = builder.alloc_qubits(1)[0]
        groups = locator + image
        inputs = [[q for q in row] for row in groups]
        changes = [(inputs[offset+i][a], inputs[offset+i][b])
                   for offset, size in ((0, len(locator)), (len(locator), len(image)))
                   for i in range(1, size) for a, b in updates[i-1]]
        controls, targets = zip(*changes)
        for pos in range(first, min(first+CHUNK, ORDER)):
            for term in locator[1:]:
                builder.cx(term, locator[0])
            for term in image[1:]:
                builder.cx(term, image[0])
            with root_indicator(builder, locator[0], scratch) as root:
                for qubit, bit in zip(image[0], masks[pos]):
                    builder.push_condition(bit)
                    builder.cx(qubit, parity)
                    builder.pop_condition()
                builder.cz(root, parity)
                for qubit, bit in zip(image[0], masks[pos]):
                    builder.push_condition(bit)
                    builder.cx(qubit, parity)
                    builder.pop_condition()
            for term in image[1:]:
                builder.cx(term, image[0])
            for term in locator[1:]:
                builder.cx(term, locator[0])
            builder.cx(controls, targets)
        builder.free([parity])
        builder.free(scratch)
        yield builder.finish_circuit()


def verify(path, repeats, seed):
    circuit = km.Circuit.from_file(path)
    rng = np.random.default_rng(seed)
    shots = (RADIUS+1) * repeats
    loc_values = np.zeros((RADIUS+1, shots), dtype=np.uint32)
    img_values = np.zeros((RADIUS, shots), dtype=np.uint32)
    masks = rng.integers(0, ORDER+1, size=(ORDER, shots), dtype=np.uint32)
    signs = np.empty(shots, dtype=bool)
    for i in range(shots):
        locations = rng.choice(ORDER, i % (RADIUS+1), replace=False).tolist()
        errors = dict(zip(locations, rng.integers(1, ORDER+1, size=len(locations)).tolist()))
        locator, evaluator = key_equation(syndromes(errors))
        image = preimage(locator, evaluator)
        for location, value in errors.items():
            if field.evaluate(image, field.POWERS[-location]) != value:
                raise ValueError('Classically generated preimage disagrees with a planted error')
        loc_values[:len(locator), i] = locator
        img_values[:len(image), i] = image
        signs[i] = sum((int(masks[pos, i]) & mag).bit_count() for pos, mag in errors.items()) & 1
    registers = circuit.register_data
    q = [w for prefix, values in (('L', loc_values), ('P', img_values))
         for i in range(len(values)) for w in registers[f'{prefix}{i}']]
    c = [bit for i in range(ORDER) for bit in registers[f'E{i}']]
    rest = [km.q(i) for i in range(circuit.num_qubits) if km.q(i) not in q]
    inputs = planes(np.vstack((loc_values, img_values)))
    sim = km.Simulator(batch_size=shots, seed=seed, counting_operations=True)
    sim.use_same_registers_as(circuit)
    sim.write_across_shots(q, inputs)
    sim.write_across_shots(c, planes(masks))
    sim.do(circuit)
    errors = (sim.read_across_shots(q) != inputs).any(axis=0)
    errors |= sim.read_across_shots(rest).any(axis=0)
    errors |= sim.read_phase_flipped_across_shots() != signs
    measured = sim.operation_statistics().num_toffoli_like
    return dict(scope='Full-field readout stage, classical preimage preparation',
                qubits=circuit.num_qubits, shots=shots, weights=list(range(RADIUS+1)),
                mean_toffoli=measured/shots, errors=int(errors.sum()), circuit_sha256=sha256(path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--seed', type=int, default=20261212)
    parser.add_argument('--repeats', type=int, default=4)
    args = parser.parse_args()
    if args.report.exists() or args.repeats <= 0:
        parser.error('Use a fresh report path and positive repetitions')
    start = time.monotonic()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'readout.kmb'
        write_staged_kmb(family(), path)
        report = verify(path, args.repeats, args.seed)
    report.update(seconds=time.monotonic()-start, seed=args.seed)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report))
    return int(bool(report['errors']))


if __name__ == '__main__':
    raise SystemExit(main())
