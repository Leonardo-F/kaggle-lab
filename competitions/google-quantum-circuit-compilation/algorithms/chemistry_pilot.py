"""Compile the V2.8 DFTHCSOS ANGLE family from a local angle checkpoint."""

from pathlib import Path
from tempfile import TemporaryDirectory

import kickmix as km
import numpy as np


ANGLE_BITS = 11
BATCH_WIDTH = 5
# The selected V2.8 layout uses untiled lookups for batches 0–5,
# then six inner address bits for batch 6 and five for batches 7–14.
_INNER_ADDRESS_BITS = (11,) * 6 + (6,) + (5,) * 8
_ANGLE_SHAPE = (3976, BATCH_WIDTH * len(_INNER_ADDRESS_BITS))
_CHECKPOINT_FIELDS = {'tree_edges', 'U', 'W', 'H2_I', 'H1_I', 'Hsym_lower', 'angle_words'}


def _angle_deltas(words: np.ndarray) -> np.ndarray:
    """XOR each batch with the preceding batch from the original table."""
    batches = words.reshape(len(words), -1, BATCH_WIDTH).transpose(1, 0, 2)
    deltas = batches.copy()
    deltas[1:] ^= batches[:-1]
    return deltas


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


def _xor_word(builder, control, target, word):
    for index, qubit in enumerate(target):
        if word >> index & 1:
            builder.cx(control, qubit)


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


def _compile_xor_table(delta: np.ndarray, inner_bits: int) -> km.Circuit:
    """XOR one batch into its word registers and clear all temporary wires."""
    num_rows, num_words = delta.shape
    address_bits = (num_rows - 1).bit_length()
    rows = [
        sum(int(value) << (ANGLE_BITS * index) for index, value in enumerate(row))
        for row in delta
    ]
    rows.extend([0] * ((1 << address_bits) - num_rows))
    basis, coefficients = _basis_coordinates(
        even ^ odd for even, odd in zip(rows[::2], rows[1::2])
    )

    builder = km.CircuitBuilder()
    address = builder.create_quantum_register(address_bits, 'selection')
    words = km.array([
        qubit
        for index in range(num_words)
        for qubit in builder.create_quantum_register(ANGLE_BITS, f'word_{index}')
    ])
    low, high = address[0], address[1:]
    # The SDK lookup erasure requires workspace for the measurement decode.
    half = len(high) // 2
    padding = max(0, (1 << half) - half - len(basis))
    scratch = builder.alloc_qubits(len(basis) + padding)

    def load_pair(index, match):
        _xor_word(builder, match, words, rows[2 * index])
        _xor_word(builder, match, scratch[:len(basis)], coefficients[index])

    num_pairs = (num_rows + 1) // 2
    if inner_bits >= len(high):
        with builder.unary_iteration(high) as cursor:
            for index in range(num_pairs):
                cursor.move_to(index)
                load_pair(index, cursor.match_qubit)
    else:
        inside, prefix = high[:inner_bits], high[inner_bits:]
        flag = builder.alloc_qubits(1)[0]
        tile_size = 1 << inner_bits
        for tile, start in enumerate(range(0, num_pairs, tile_size)):
            _xor_prefix_match(builder, prefix, tile, flag)
            with builder.unary_iteration(inside, control=flag) as cursor:
                for offset in range(min(tile_size, num_pairs - start)):
                    cursor.move_to(offset)
                    load_pair(start + offset, cursor.match_qubit)
            _xor_prefix_match(builder, prefix, tile, flag)
        builder.free(flag)

    # Odd addresses add a linear combination of the basis rows to the even word.
    flag = builder.alloc_qubits(1)[0]
    for index, row in enumerate(basis):
        if row.bit_count() == 1:
            builder.ccx(low, scratch[index], words[row.bit_length() - 1])
        else:
            builder.init_and(low, scratch[index], flag)
            _xor_word(builder, flag, words, row)
            builder.del_and(low, scratch[index], flag)
    builder.free(flag)
    builder.del_lookup(table=coefficients, address=high, target=scratch)
    builder.free(scratch)
    return builder.finish_circuit()


def build_pilot(angle_table: Path, output: Path) -> None:
    """Build the Pilot ANGLE circuits and factorization into an empty directory."""
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError('DFTHCSOS output must be an empty directory')

    with np.load(angle_table, allow_pickle=False) as checkpoint:
        if set(checkpoint.files) != _CHECKPOINT_FIELDS:
            raise ValueError('Expected the six factorization/tree fields and angle_words')
        words = checkpoint['angle_words']
        if (words.shape != _ANGLE_SHAPE or words.dtype.kind not in 'iu'
                or words.min() < 0 or words.max() >= 1 << ANGLE_BITS):
            raise ValueError('Expected a 3976 by 75 table of unsigned 11-bit angle words')
        # Keep the checkpoint field order for reproducible NPZ serialization.
        data = {key: checkpoint[key] for key in checkpoint.files if key != 'angle_words'}
    if data['tree_edges'].shape != (words.shape[1], 2):
        raise ValueError('Expected one Givens-tree edge per angle column')

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix='.chemistry-') as directory:
        staged = Path(directory)
        for batch, (delta, inner_bits) in enumerate(zip(_angle_deltas(words), _INNER_ADDRESS_BITS)):
            circuit = _compile_xor_table(delta, inner_bits)
            if circuit.num_qubits > 128:
                raise ValueError(f'ANGLE batch {batch} exceeds 128 qubits')
            circuit.to_file(staged / f'angle_k_{batch}.kmb', format='kmb')
        np.savez_compressed(staged / 'submission.npz', **data)
        staged.replace(output)
