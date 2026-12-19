"""Fixed-register Schur extraction and rational synthesis for the DQI Pilot."""
from functools import cache
from typing import NamedTuple

from .arithmetic import (
    GateList,
    change_basis,
    extension_multiply_add,
    extension_product_phase,
    inverse_xor,
    invert_extension,
    linear_ops,
    linear_xor,
    multiply_add,
)
from .field import (
    DEGREE,
    NODES,
    ORDER,
    POLY,
    QUADS,
    RADIUS,
    constant_columns,
    evaluate,
    extension_inv,
    extension_mul,
    inv,
    lagrange,
    mul,
    power,
)

SYNDROME_WORDS = 2 * RADIUS
SYNDROME_WIDTH = DEGREE * SYNDROME_WORDS
FRAME_WIDTH = 2 * DEGREE
SEED_WIDTH = 3 * DEGREE


class SynthesisStep(NamedTuple):
    frame: list[int]
    numerator: list[int]
    denominator: list[int]
    length: int
    node_index: int


def _synthesis_layout():
    num = list(range(SYNDROME_WIDTH, SYNDROME_WIDTH + FRAME_WIDTH))
    den = list(range(SYNDROME_WIDTH + FRAME_WIDTH, SYNDROME_WIDTH + SEED_WIDTH))
    steps = []
    for length, i in enumerate(reversed(range(RADIUS)), 1):
        frame = list(range(FRAME_WIDTH * i, FRAME_WIDTH * (i + 1)))
        steps.append(SynthesisStep(frame, num, den, length, i))
        num, den = frame + den, num
    return steps, num, den


SYNTHESIS_STEPS, NUMERATOR_WIRES, DENOMINATOR_WIRES = _synthesis_layout()


@cache
def _sample_ops():
    # For a syndrome basis word j, POLY[j + 1:] is the polynomial part of
    # POLY(x) / x^(j+1). Evaluate it at each fixed quadratic node.
    columns = []
    for word in range(SYNDROME_WORDS):
        samples = [evaluate(POLY[word + 1:], point, extension_mul) for point in NODES]
        for bit in range(DEGREE):
            values = [mul(1 << bit, w & ORDER) | (mul(1 << bit, w >> DEGREE) << DEGREE) for w in samples]
            columns.append(sum(value << (FRAME_WIDTH * i) for i, value in enumerate(values)))
    return linear_ops(tuple(columns))


def emit_samples(builder, wires, reverse=False):
    ops = _sample_ops()
    if reverse:
        ops = ops[::-1]
    builder.cx([wires[a] for a, _ in ops], [wires[b] for _, b in ops])


def _add_affine(builder, source, target, i, j):
    # y_j ^= y_i + high(y_i) * (node_i XOR node_j).
    delta = (NODES[i] ^ NODES[j]) & ORDER
    columns = [1 << bit for bit in range(FRAME_WIDTH)]
    for bit in range(DEGREE):
        columns[DEGREE + bit] ^= mul(1 << bit, delta)
    linear_xor(builder, source, target, columns)


def emit_extraction(builder, wires, i, reverse=False):
    source = wires[FRAME_WIDTH * i:FRAME_WIDTH * (i + 1)]
    for j in range(i + 1, RADIUS):
        target = wires[FRAME_WIDTH * j:FRAME_WIDTH * (j + 1)]
        factor = evaluate(QUADS[i], NODES[j], extension_mul)
        if reverse:
            inverse = extension_inv(factor)
            change_basis(builder, target, [extension_mul(inverse, 1 << bit) for bit in range(FRAME_WIDTH)])
        else:
            _add_affine(builder, source, target, i, j)
        invert_extension(builder, target)
        if reverse:
            _add_affine(builder, source, target, i, j)
        else:
            change_basis(builder, target, [extension_mul(factor, 1 << bit) for bit in range(FRAME_WIDTH)])


def emit_affine_frames(builder, wires):
    for i, point in enumerate(NODES):
        start = FRAME_WIDTH * i
        high = wires[start + DEGREE:start + FRAME_WIDTH]
        low = wires[start:start + DEGREE]
        linear_xor(builder, high, low, constant_columns(point & ORDER))


def _xor_word(builder, source, target):
    for a, b in zip(source, target):
        builder.cx(a, b)


def emit_selector(builder, wires):
    seed = wires[SYNDROME_WIDTH:]
    q0, q1, d0 = seed[:DEGREE], seed[DEGREE:FRAME_WIDTH], seed[FRAME_WIDTH:]
    registers = [builder.alloc_qubits(DEGREE) for _ in range(4)]
    u, v, s, t = registers
    builder.x(u[0])
    history = []
    for i in range(RADIUS):
        a = wires[FRAME_WIDTH * i:FRAME_WIDTH * i + DEGREE]
        c = wires[FRAME_WIDTH * i + DEGREE:FRAME_WIDTH * (i + 1)]
        history.append((u, v, s, t, a, c))
        multiply_add(builder, u, c, s)
        multiply_add(builder, u, a, t)
        multiply_add(builder, v, c, t)
        _xor_word(builder, u, v)
        u, v, s, t = s, t, u, v

    # For a nonzero u, XOR (q0, q1; 1), with q1 = s/u and q0 = (t + v*q1)/u.
    inverse = builder.alloc_qubits(DEGREE)
    inverse_xor(builder, u, inverse)
    temp = builder.alloc_qubits(DEGREE)
    multiply_add(builder, s, inverse, temp)
    _xor_word(builder, temp, q1)
    multiply_add(builder, v, temp, t)
    multiply_add(builder, t, inverse, q0)
    multiply_add(builder, v, temp, t)
    multiply_add(builder, s, inverse, temp)
    builder.free(temp)
    inverse_xor(builder, u, inverse)
    builder.free(inverse)

    # The other chart, u=0, uses (1, 0; 0).
    zero = builder.alloc_qubits(1)[0]
    builder.flip_if_equal(u, 0, target=zero)
    builder.cx(zero, q0[0])
    builder.x(d0[0])
    builder.cx(zero, d0[0])
    builder.flip_if_equal(u, 0, target=zero)
    builder.free([zero])
    for u, v, s, t, a, c in reversed(history):
        _xor_word(builder, u, v)
        multiply_add(builder, v, c, t)
        multiply_add(builder, u, a, t)
        multiply_add(builder, u, c, s)
    builder.x(registers[0][0])
    builder.free([wire for register in registers for wire in register])


def _word(index):
    return list(range(DEGREE * index, DEGREE * (index + 1)))


def _input_form(gates, registers, coefficients):
    pivot = next(i for i, coeff in enumerate(coefficients) if coeff)
    target = registers[pivot]
    change_basis(gates, target, constant_columns(coefficients[pivot]))
    for i, (word, coeff) in enumerate(zip(registers, coefficients)):
        if i != pivot and coeff:
            linear_xor(gates, word, target, constant_columns(coeff))
    return target


def _monic_quadratic_quotient(poly, quadratic):
    quotient = [0] * (len(poly) - 2)
    remainder = list(poly)
    for i in reversed(range(len(quotient))):
        coefficient = remainder[i + 2]
        quotient[i] = coefficient
        remainder[i] ^= mul(quadratic[0], coefficient)
        remainder[i + 1] ^= mul(quadratic[1], coefficient)
    return quotient


def _quotient_gates(length, node_index):
    # L(x) N(x) is at most degree length+1. Use its values at length+2
    # interpolation points to XOR the quotient by the node's quadratic.
    gates = GateList()
    frame = [_word(0), _word(1)]
    num = [_word(j + 2) for j in range(length + 1)]
    den = [_word(j + length + 3) for j in range(length)]
    for point, basis in lagrange(length + 2):
        quotient = _monic_quadratic_quotient(basis, QUADS[node_index])
        if not any(quotient):
            continue
        start = len(gates.ops)
        a = _input_form(gates, frame, [1, point])
        value = _input_form(gates, num, [power(point, j) for j in range(length + 1)])
        pivot = next(j for j, coefficient in enumerate(quotient) if coefficient)
        target = den[pivot]
        scale = inv(quotient[pivot])
        for j, coefficient in enumerate(quotient):
            if j != pivot and coefficient:
                linear_xor(gates, target, den[j], constant_columns(mul(coefficient, scale)))
        change_basis(gates, target, constant_columns(scale))
        prepare = gates.ops[start:]
        multiply_add(gates, a, value, target)
        gates.ops.extend(reversed(prepare))
    return gates


def _scale_frame(builder, frame, value, reverse):
    if reverse:
        invert_extension(builder, value)
    product = builder.alloc_qubits(FRAME_WIDTH)
    extension_multiply_add(builder, frame, value, product)
    invert_extension(builder, value)
    measurement = builder.alloc_bits(FRAME_WIDTH)
    builder.hmr(frame, measurement)
    extension_product_phase(builder, value, product, measurement)
    builder.bit_store(measurement, False)
    builder.free(measurement)
    for a, b in zip(frame, product):
        builder.cx(b, a)
        builder.cx(a, b)
    builder.free(product)
    if not reverse:
        invert_extension(builder, value)


def emit_synthesis(builder, wires, step, reverse=False):
    frame = [wires[i] for i in step.frame]
    num = [wires[i] for i in step.numerator]
    den = [wires[i] for i in step.denominator]
    point = NODES[step.node_index]
    quadratic = QUADS[step.node_index]

    # Compose or split quotient and remainder in the same storage.
    combined = frame + den
    columns = [1 << bit for bit in range(FRAME_WIDTH)]
    for j in range(step.length):
        for bit in range(DEGREE):
            columns.append(sum(mul(c, 1 << bit) << (DEGREE * (j + i)) for i, c in enumerate(quadratic)))
    quotient = _quotient_gates(step.length, step.node_index)
    if reverse:
        change_basis(builder, combined, columns, reverse=True)
    else:
        quotient.emit(builder, frame + num + den)

    # Borrow two coefficient words to evaluate N at this node, then restore them.
    value = num[:FRAME_WIDTH]
    affine = constant_columns(point & ORDER)
    eval_columns = [
        evaluate([0] * j + [1 << bit], point, extension_mul)
        for j in range(2, step.length + 1)
        for bit in range(DEGREE)
    ]
    linear_xor(builder, value[DEGREE:], value[:DEGREE], affine)
    linear_xor(builder, num[FRAME_WIDTH:], value, eval_columns)
    flag = builder.alloc_qubits(1)[0]
    builder.flip_if_equal(value, 0, target=flag)
    builder.cx(flag, value[0])
    linear_xor(builder, frame[DEGREE:], frame[:DEGREE], affine)
    _scale_frame(builder, frame, value, reverse)
    linear_xor(builder, frame[DEGREE:], frame[:DEGREE], affine)
    builder.cx(flag, value[0])
    builder.flip_if_equal(value, 0, target=flag)
    builder.free([flag])
    linear_xor(builder, num[FRAME_WIDTH:], value, eval_columns)
    linear_xor(builder, value[DEGREE:], value[:DEGREE], affine)

    if reverse:
        quotient.emit(builder, frame + num + den)
    else:
        change_basis(builder, combined, columns)
