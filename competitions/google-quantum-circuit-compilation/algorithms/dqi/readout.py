"""Cyclic Chien evaluation and root-conditioned phase readout."""
from functools import cache

from .arithmetic import cubic_inverse_factors, linear_ops
from .field import BASIS12, COORDS4, DEGREE, POLY, POWERS, PRODUCTS4, constant_columns, evaluate, inv, mul
from .schur import DENOMINATOR_WIRES, NUMERATOR_WIRES


def _parity_inplace(builder, wires, mask, reverse=False):
    active = [wire for i, wire in enumerate(wires) if mask >> i & 1]
    remaining = active[1:]
    for wire in reversed(remaining) if reverse else remaining:
        builder.cx(wire, active[0])
    return active[0]


def _dual_inverse_phase(builder, derivative, functional, is_root):
    with cubic_inverse_factors(builder, derivative) as (cofactors, inverse_norm):
        masked_norm = builder.alloc_qubits(4)
        for a, b in zip(inverse_norm, masked_norm):
            builder.init_and(is_root, a, b)
        for block, cofactor in enumerate(cofactors):
            target = functional[4 * block:4 * block + 4]
            for left_mask, right_mask, value in PRODUCTS4:
                word = COORDS4[value]
                a = _parity_inplace(builder, cofactor, left_mask)
                b = _parity_inplace(builder, masked_norm, right_mask)
                c = _parity_inplace(builder, target, word)
                builder.ccz(a, b, c)
                _parity_inplace(builder, target, word, reverse=True)
                _parity_inplace(builder, masked_norm, right_mask, reverse=True)
                _parity_inplace(builder, cofactor, left_mask, reverse=True)
        for a, b in zip(inverse_norm, masked_norm):
            builder.del_and(is_root, a, b)
        builder.free(masked_norm)


def _dual_mask_ops(numerator, functional, factor):
    # Form the dual functional in cubic coordinates. Each column is selected
    # by the corresponding classical mask bit.
    terms = [
        (numerator[i], functional[j], mul(mul(1 << i, basis), factor))
        for j, basis in enumerate(BASIS12)
        for i in range(DEGREE)
    ]
    rows = []
    for bit in range(DEGREE):
        selected = [(a, b) for a, b, value in terms if value >> bit & 1]
        rows.append(([a for a, _ in selected], [b for _, b in selected]))
    return rows


def _apply_dual_mask(builder, mask, rows):
    for bit, (controls, targets) in zip(mask, rows):
        builder.push_condition(bit)
        builder.cx(controls, targets)
        builder.pop_condition()


def phase_at_root(builder, numerator, denominator, derivative, mask, factor):
    """Apply the phase of the masked residue and restore every input."""
    builder.x(denominator)
    root = builder.alloc_qubits(DEGREE - 1)
    builder.init_and(denominator[0], denominator[1], root[0])
    for i in range(2, DEGREE):
        builder.init_and(root[i - 2], denominator[i], root[i - 1])
    functional = builder.alloc_qubits(DEGREE)
    rows = _dual_mask_ops(numerator, functional, factor)
    _apply_dual_mask(builder, mask, rows)
    _dual_inverse_phase(builder, derivative, functional, root[-1])
    _apply_dual_mask(builder, mask, rows)
    builder.free(functional)
    for i in reversed(range(2, DEGREE)):
        builder.del_and(root[i - 2], denominator[i], root[i - 1])
    builder.del_and(denominator[0], denominator[1], root[0])
    builder.free(root)
    builder.x(denominator)


@cache
def _update_ops():
    ops = []
    for indices in (NUMERATOR_WIRES, DENOMINATOR_WIRES):
        for j in range(1, len(indices) // DEGREE):
            start = DEGREE * j
            ops.extend((indices[start + a], indices[start + b]) for a, b in linear_ops(constant_columns(POWERS[j])))
    return ops


def _coefficient_words(wires, indices):
    return [[wires[i] for i in indices[j:j + DEGREE]] for j in range(0, len(indices), DEGREE)]


def emit_scan(builder, wires, masks, start, stop):
    num = _coefficient_words(wires, NUMERATOR_WIRES)
    den = _coefficient_words(wires, DENOMINATOR_WIRES)
    update = _update_ops()
    controls, targets = [wires[a] for a, _ in update], [wires[b] for _, b in update]
    den_terms = [den[1]] + den[2::2]
    for position in range(start, stop):
        # Coefficient word j already holds coefficient * alpha^(position*j).
        for word in num[1:]:
            builder.cx(word, num[0])
        for word in den[3::2]:
            builder.cx(word, den[1])
        for word in den_terms:
            builder.cx(word, den[0])
        # The odd powers sum to x D'(x); the remaining factor is 1/POLY(x).
        factor = inv(evaluate(POLY, POWERS[position]))
        phase_at_root(builder, num[0], den[0], den[1], masks[position], factor)
        for word in den_terms:
            builder.cx(word, den[0])
        for word in den[3::2]:
            builder.cx(word, den[1])
        for word in num[1:]:
            builder.cx(word, num[0])
        builder.cx(controls, targets)
