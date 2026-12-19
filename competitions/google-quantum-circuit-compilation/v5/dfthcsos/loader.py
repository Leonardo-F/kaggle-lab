"""V5 clean-room ANGLE-table XOR loader (12-bit baseline-table variant).

The official baseline gives a 3,976 x 75 table of 12-bit angle words and the
six factorization/tree arrays.  The same 75 words can be streamed in batches:
circuit k XORs ``delta[k, a] = batch[k, a] XOR batch[k-1, a]`` into the word
registers, where the last batch is zero padded.  This loader implements that
purpose-built table with the GF(2) channel basis used in the V3/V4 research
lineage, now rewritten as a standalone V5 module (no legacy imports).

Default configuration: 2 words per circuit (38 circuits), 4 low address bits,
6 bank address bits, shared high decoder: 118 qubits per ANGLE and 64,356
Toffoli-like gates across both passes.
"""

from __future__ import annotations

from pathlib import Path

import kickmix as km
import numpy as np


ANGLE_BITS = 12
BATCH_WIDTH = 2
LOW_BITS = 4
BANK_BITS = 6
ANGLE_SHAPE = (3976, 75)
ANGLE_WIDTH_LIMIT = 128
SIX_KEYS = ('U', 'W', 'H2_I', 'H1_I', 'Hsym_lower', 'tree_edges')


def _basis_coordinates(values):
    """Encode words in an ordered GF(2) basis by eliminating high set bits."""
    pivots, basis, coordinates = {}, [], []
    for value in values:
        remainder, coordinate = value, 0
        while remainder:
            pivot = remainder.bit_length() - 1
            if pivot in pivots:
                row, bit = pivots[pivot]
                remainder ^= row
                coordinate ^= bit
            else:
                bit = 1 << len(basis)
                basis.append(remainder)
                pivots[pivot] = (remainder, bit)
                coordinate ^= bit
                break
        coordinates.append(coordinate)
    return basis, coordinates


def _xor_prefix_match(builder, prefix, address, flag):
    """Toggle a prefix flag and release the intermediate ANDs immediately."""
    negated = [qubit for index, qubit in enumerate(prefix) if not (address >> index & 1)]
    for qubit in negated:
        builder.x(qubit)
    if len(prefix) == 1:
        builder.cx(prefix[0], flag)
    else:
        scratch = builder.alloc_qubits(len(prefix) - 2)
        left = prefix[0]
        and_gates = []
        for right, target in zip(prefix[1:-1], scratch):
            builder.init_and(left, right, target)
            and_gates.append((left, right, target))
            left = target
        builder.ccx(left, prefix[-1], flag)
        for gate in reversed(and_gates):
            builder.del_and(*gate)
        builder.free(scratch)
    for qubit in negated:
        builder.x(qubit)


def _decoder_steps(address, flags):
    """Return the parent, control and child of each in-place decoder split."""
    return [
        (flags[i], bit, flags[i + (1 << level)])
        for level, bit in enumerate(address)
        for i in range(1 << level)
    ]


def _decode(builder, steps):
    for parent, bit, child in steps:
        builder.init_and(parent, bit, child)
        builder.cx(child, parent)


def _undo_decode(builder, steps):
    for parent, bit, child in reversed(steps):
        builder.cx(child, parent)
        builder.del_and(parent, bit, child)


def _toggle_prefix(builder, prefix, index, target):
    if prefix:
        _xor_prefix_match(builder, prefix, index, target)
    else:
        builder.x(target)


def _xor_mask(builder, flags, mask, target):
    while mask:
        low_bit = mask & -mask
        builder.cx(flags[low_bit.bit_length() - 1], target)
        mask ^= low_bit


def _emit_product(builder, loads, temporary, output):
    for flags, mask, target in loads:
        _xor_mask(builder, flags, mask, target)
    builder.ccx(temporary[0], temporary[1], output)
    for flags, mask, target in reversed(loads):
        _xor_mask(builder, flags, mask, target)


def _emit_column(builder, columns, high_flags, low_flags, temporary, target,
                 shared_high):
    high_correction = 0 if shared_high else columns[0]
    basis, coordinates = _basis_coordinates(column ^ high_correction for column in columns)
    terms = [
        (high_mask, sum(((coord >> index) & 1) << low
                        for low, coord in enumerate(coordinates)))
        for index, high_mask in enumerate(basis)
    ]
    low_correction = 0
    left, right = temporary
    for (a, b), (c, d) in zip(terms[::2], terms[1::2]):
        loads = (
            (high_flags, a, left),
            (low_flags, d, left),
            (high_flags, c, right),
            (low_flags, b, right),
        )
        _emit_product(builder, loads, temporary, target)
        high_correction ^= a & c
        low_correction ^= b & d
    if len(terms) % 2:
        a, b = terms[-1]
        _emit_product(builder, ((high_flags, a, left), (low_flags, b, right)),
                      temporary, target)
    _xor_mask(builder, high_flags, high_correction, target)
    _xor_mask(builder, low_flags, low_correction, target)


def compile_xor_table(delta: np.ndarray, *, bits: int = ANGLE_BITS,
                      low_bits: int = LOW_BITS, bank_bits: int = BANK_BITS,
                      shared_high: bool = True,
                      bit_order: tuple[int, ...] | None = None) -> km.Circuit:
    """XOR one padded lookup table into the word register bits.

    ``bit_order`` optionally maps the decoder's bit positions (low bank,
    high bank, prefix, from least to most significant) onto selection-register
    bits.  Callers must pass the matching row permutation of ``delta`` (row
    index b maps to original address a with bit k of b equal to bit
    ``bit_order[k]`` of a).
    """
    if delta.ndim != 2 or not delta.size or delta.dtype.kind not in 'iu':
        raise ValueError('Expected a nonempty integer lookup table')
    num_rows, num_words = delta.shape
    address_bits = (num_rows - 1).bit_length()
    prefix_bits = address_bits - low_bits - bank_bits
    if min(low_bits, bank_bits, prefix_bits) < 0 or bits < 1:
        raise ValueError('Decoder widths must fit the lookup address and words')
    low_size, high_size = 1 << low_bits, 1 << bank_bits
    width = (address_bits + num_words * bits + low_size + high_size + 2
             + max(0, prefix_bits - 2))
    if width > ANGLE_WIDTH_LIMIT:
        raise ValueError(f'ANGLE lookup needs {width} qubits, exceeding {ANGLE_WIDTH_LIMIT}')
    if delta.min() < 0 or delta.max() >= 1 << bits:
        raise ValueError(f'Expected unsigned {bits}-bit lookup words')

    rows = [sum(int(value) << (bits * i) for i, value in enumerate(row)) for row in delta]
    rows.extend([0] * ((1 << address_bits) - num_rows))
    builder = km.CircuitBuilder()
    selection = builder.create_quantum_register(address_bits, 'selection')
    if bit_order is None:
        address = selection
    else:
        if sorted(bit_order) != list(range(address_bits)):
            raise ValueError('bit_order must be a permutation of the address bits')
        address = [selection[i] for i in bit_order]
    output = km.array([wire for i in range(num_words)
                       for wire in builder.create_quantum_register(bits, f'word_{i}')])
    low_flags = builder.alloc_qubits(low_size)
    high_flags = builder.alloc_qubits(high_size)
    temporary = builder.alloc_qubits(2)

    low_steps = _decoder_steps(address[:low_bits], low_flags)
    high_end = low_bits + bank_bits
    high_steps = _decoder_steps(address[low_bits:high_end], high_flags)
    prefix = address[high_end:]
    if shared_high:
        global_steps, global_flag = high_steps, high_flags[0]
        local_steps, local_flag = low_steps, low_flags[0]
    else:
        global_steps, global_flag = low_steps, low_flags[0]
        local_steps, local_flag = high_steps, high_flags[0]

    builder.x(global_flag)
    _decode(builder, global_steps)
    block_size = low_size * high_size
    for index, start in enumerate(range(0, num_rows, block_size)):
        _toggle_prefix(builder, prefix, index, local_flag)
        _decode(builder, local_steps)
        block = rows[start:start + block_size]
        for bit, target in enumerate(output):
            columns = [
                sum(((block[high * low_size + low] >> bit) & 1) << high
                    for high in range(high_size))
                for low in range(low_size)
            ]
            _emit_column(builder, columns, high_flags, low_flags, temporary,
                         target, shared_high)
        _undo_decode(builder, local_steps)
        _toggle_prefix(builder, prefix, index, local_flag)
    _undo_decode(builder, global_steps)
    builder.x(global_flag)

    builder.free(temporary)
    builder.free(high_flags)
    builder.free(low_flags)
    return builder.finish_circuit()


def split_batches(words: np.ndarray, batch_width: int = BATCH_WIDTH) -> np.ndarray:
    """Pad 75 words to a multiple of batch_width and return XOR deltas."""
    if words.ndim != 2 or words.shape[1] != ANGLE_SHAPE[1]:
        raise ValueError('Expected a (rows, 75) angle table')
    pad = ((words.shape[1] + batch_width - 1) // batch_width) * batch_width
    padded = np.zeros((words.shape[0], pad), dtype=np.int64)
    padded[:, :words.shape[1]] = words
    batches = padded.reshape(words.shape[0], -1, batch_width).transpose(1, 0, 2).copy()
    deltas = batches.copy()
    deltas[1:] ^= batches[:-1]
    return deltas
