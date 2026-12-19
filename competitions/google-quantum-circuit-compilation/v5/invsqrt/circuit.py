"""V5 clean-room Invsqrt circuit prototype.

The circuit computes, for every 22-bit x in [1, 3,133,452],

    |x>|0...0> -> exp(2 pi i / sqrt(x)) |x>|0...0>

using the numerical model in :mod:`v5.invsqrt.model`.

Architecture (parity-normalized quadratic):
  1. leading-zero count z (5 flags), normalize y = x << z;
  2. 8-bit address = parity || y[14:21], residual r = y[0:14];
  3. coarse phase word A[address] scaled by 2**k with k = z // 2;
  4. (delta phase) -D[address] * r + C[address] * r**2, also scaled by 2**k;
  5. uncompute everything and restore x.

Only the coarse phase block exists in this first prototype.
"""

from __future__ import annotations

from fractions import Fraction

import kickmix as km

from v5.invsqrt import model
from v5.spec import INVSQRT


WIDTH = INVSQRT['width']
TOP = model.TOP
FLAGS = 5
PHASE_BITS = model.PHASE_BITS


def _z_pow_phases(register):
    """Phase rotation for each integer bit at scale 2**PHASE_BITS turns."""
    return [Fraction(1 << bit, 1 << (PHASE_BITS - 1)) for bit in range(PHASE_BITS)]


def _normalize(builder, x, flags):
    stages = [(1 << i, flags[i]) for i in reversed(range(FLAGS))]
    for shift, flag in stages:
        builder.flip_if_equal(x[WIDTH - shift:], 0, target=flag)
        builder.left_rotate(x, shift, control=flag)
    return stages


def _restore(builder, x, flags):
    stages = [(1 << i, flags[i]) for i in reversed(range(FLAGS))]
    for shift, flag in reversed(stages):
        builder.right_rotate(x, shift, control=flag)
        builder.flip_if_equal(x[WIDTH - shift:], 0, target=flag)


def _address(x, flags):
    # model address = (parity << 7) | mantissa, little-endian: mantissa bits
    # are bits 14..20 of the normalized value, parity is the top bit.
    return km.array([*x[model.RESIDUAL_BITS:TOP], flags[0]])


def build_coarse_only() -> km.Circuit:
    """Build the coarse-phase-only prototype (not a valid final submission)."""
    a_table = [int(v) for v in model.MODEL['A']]
    builder = km.CircuitBuilder()
    x = builder.create_quantum_register(WIDTH, 'x')
    flags = builder.alloc_qubits(FLAGS)
    _normalize(builder, x, flags)

    word = builder.alloc_qubits(30)
    builder.init_lookup(table=a_table, address=_address(x, flags), target=word)
    extra = builder.alloc_qubits(PHASE_BITS - 30)
    scaled = word + extra
    for i in range(4):
        builder.left_rotate(scaled, 1 << i, control=flags[1 + i])
    for bit, exponent in enumerate(_z_pow_phases(scaled)):
        if bit < PHASE_BITS:
            builder.z_pow(scaled[bit], exponent)
    for i in reversed(range(4)):
        builder.right_rotate(scaled, 1 << i, control=flags[1 + i])
    builder.free(extra)
    builder.del_lookup(table=a_table, address=_address(x, flags), target=word)
    builder.free(word)
    _restore(builder, x, flags)
    return builder.finish_circuit()
