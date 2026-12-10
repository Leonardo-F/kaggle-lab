"""Build the independent V3 ANGLE lookup family from a local checkpoint."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

import kickmix as km
import numpy as np

from ..chemistry_pilot import _basis_coordinates, _xor_prefix_match
from ..submission import ARRAY_KEYS


ANGLE_BITS = 11
BATCH_WIDTH = 3
LOW_BITS = 4
BANK_BITS = 6
_ANGLE_SHAPE = (3976, 75)
_ANGLE_WIDTH_LIMIT = 128


def _decoder_steps(address, flags):
    """Return the parent, control and child of each in-place decoder split."""
    return [
        (flags[i], bit, flags[i + (1 << level)])
        for level, bit in enumerate(address)
        for i in range(1 << level)
    ]


def _decode(builder, steps):
    # Split a parent flag into (parent & ~bit, parent & bit).
    for parent, bit, child in steps:
        builder.init_and(parent, bit, child)
        builder.cx(child, parent)


def _undo_decode(builder, steps):
    for parent, bit, child in reversed(steps):
        builder.cx(child, parent)
        builder.del_and(parent, bit, child)


def _toggle_prefix(builder, prefix, index, target):
    if len(prefix):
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


def _emit_column(builder, columns, high_flags, low_flags, temporary, target, shared_high):
    # With the low bank decoded globally, the first truth-table column
    # contributes a high-only term. With the high bank shared, every
    # column must retain the low bank's prefix condition.
    high_correction = 0 if shared_high else columns[0]
    basis, coordinates = _basis_coordinates(column ^ high_correction for column in columns)
    terms = [
        (high_mask, sum(((coord >> index) & 1) << low for low, coord in enumerate(coordinates)))
        for index, high_mask in enumerate(basis)
    ]
    low_correction = 0
    left, right = temporary
    for (a, b), (c, d) in zip(terms[::2], terms[1::2]):
        # (A xor D)(C xor B) = AB xor CD xor AC xor BD over GF(2).
        # The two single-bank cross terms reduce to intersections because
        # each decoder is one-hot or all zero outside its active prefix.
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
        _emit_product(builder, ((high_flags, a, left), (low_flags, b, right)), temporary, target)
    _xor_mask(builder, high_flags, high_correction, target)
    _xor_mask(builder, low_flags, low_correction, target)


def compile_xor_table(
    delta: np.ndarray,
    *,
    bits: int = ANGLE_BITS,
    low_bits: int = LOW_BITS,
    bank_bits: int = BANK_BITS,
    shared_high: bool = True,
) -> km.Circuit:
    """XOR one padded lookup table with either shared-high or shared-low decoding."""
    if delta.ndim != 2 or not delta.size or delta.dtype.kind not in 'iu':
        raise ValueError('Expected a nonempty integer lookup table')
    num_rows, num_words = delta.shape
    address_bits = (num_rows - 1).bit_length()
    prefix_bits = address_bits - low_bits - bank_bits
    if min(low_bits, bank_bits, prefix_bits) < 0 or bits < 1:
        raise ValueError('Decoder widths must fit the lookup address and words')
    low_size, high_size = 1 << low_bits, 1 << bank_bits
    width = address_bits + num_words * bits + low_size + high_size + 2 + max(0, prefix_bits - 2)
    if width > _ANGLE_WIDTH_LIMIT:
        raise ValueError(f'ANGLE lookup needs {width} qubits, exceeding {_ANGLE_WIDTH_LIMIT}')
    if delta.min() < 0 or delta.max() >= 1 << bits:
        raise ValueError(f'Expected unsigned {bits}-bit lookup words')

    rows = [sum(int(value) << (bits * i) for i, value in enumerate(row)) for row in delta]
    rows.extend([0] * ((1 << address_bits) - num_rows))
    builder = km.CircuitBuilder()
    address = builder.create_quantum_register(address_bits, 'selection')
    output = km.array([
        wire
        for i in range(num_words)
        for wire in builder.create_quantum_register(bits, f'word_{i}')
    ])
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
                sum(((block[high * low_size + low] >> bit) & 1) << high for high in range(high_size))
                for low in range(low_size)
            ]
            _emit_column(builder, columns, high_flags, low_flags, temporary, target, shared_high)
        _undo_decode(builder, local_steps)
        _toggle_prefix(builder, prefix, index, local_flag)
    _undo_decode(builder, global_steps)
    builder.x(global_flag)

    builder.free(temporary)
    builder.free(high_flags)
    builder.free(low_flags)
    return builder.finish_circuit()


def _read_checkpoint(path: Path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    checkpoint = np.load(path, allow_pickle=False)
    required = ARRAY_KEYS | {'angle_words'}
    if not isinstance(checkpoint, np.lib.npyio.NpzFile):
        raise ValueError('Expected a chemistry research NPZ checkpoint')
    with checkpoint:
        if len(checkpoint.files) != len(required) or set(checkpoint.files) != required:
            raise ValueError('Expected the six factorization/tree fields and angle_words')
        words = checkpoint['angle_words']
        if (words.shape != _ANGLE_SHAPE or words.dtype.kind not in 'iu'
                or words.min() < 0 or words.max() >= 1 << ANGLE_BITS):
            raise ValueError('Expected a 3976 by 75 table of unsigned 11-bit angle words')
        # Preserve field order for byte-identical submission NPZ serialization.
        data = {key: checkpoint[key] for key in checkpoint.files if key != 'angle_words'}
    if data['tree_edges'].shape != (words.shape[1], 2):
        raise ValueError('Expected one Givens-tree edge per angle column')
    return words, data


def build(checkpoint: Path, output: Path) -> None:
    """Compile the 25 shared-bank ANGLE circuits and factorization to output."""
    if output.is_symlink() or (output.exists() and (not output.is_dir() or any(output.iterdir()))):
        raise ValueError('DFTHCSOS output must be an empty directory')
    words, data = _read_checkpoint(checkpoint)
    batches = words.reshape(len(words), -1, BATCH_WIDTH).transpose(1, 0, 2)
    deltas = batches.copy()
    deltas[1:] ^= batches[:-1]

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix='.chemistry-research-') as directory:
        staged = Path(directory)
        for index, delta in enumerate(deltas):
            circuit = compile_xor_table(delta)
            circuit.to_file(staged / f'angle_k_{index}.kmb', format='kmb')
        np.savez_compressed(staged / 'submission.npz', **data)
        staged.replace(output)
