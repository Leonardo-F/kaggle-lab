"""Build the V5 DFTHCSOS candidate from the official baseline angle table.

Input: the official ``sample_submission/dfthcsos/submission.npz`` (six
factorization/tree arrays plus its public 12-bit ``angle_words``).
Output: 38 ANGLE circuits (2 words per batch) + a six-key submission NPZ.
The coefficient arrays stay exactly those of the official baseline; only the
loader (a different, V5-owned circuit family) changes.  This is the first
legal V5 DFTHCSOS candidate; a future weight/angle refit can replace it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from v5.dfthcsos.loader import (ANGLE_SHAPE, BATCH_WIDTH, SIX_KEYS,
                                compile_xor_table, split_batches)


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(official_root: Path, output: Path) -> dict:
    sample = official_root / 'sample_submission' / 'dfthcsos' / 'submission.npz'
    source = np.load(sample, allow_pickle=False)
    words = np.array(source['angle_words'])
    if words.shape != ANGLE_SHAPE or words.min() < 0 or words.max() >= 1 << 12:
        raise ValueError(f'unexpected baseline angle table {words.shape}')
    arrays = {key: source[key] for key in SIX_KEYS}
    deltas = split_batches(words, BATCH_WIDTH)

    output.mkdir(parents=True, exist_ok=True)
    toffoli = 0
    qubit_max = 0
    started = time.time()
    for index, delta in enumerate(deltas):
        circuit = compile_xor_table(delta)
        circuit.to_file(output / f'angle_k_{index}.kmb', format='kmb')
        stats = circuit.operation_statistics()
        toffoli += int(stats.num_toffoli_like)
        qubit_max = max(qubit_max, circuit.num_qubits)
    np.savez_compressed(output / 'submission.npz', **arrays)
    return {
        'status': 'built', 'output': str(output),
        'num_circuits': len(deltas), 'batch_width': BATCH_WIDTH,
        'angle_bits': 12, 'angle_qubits_max': qubit_max,
        'angles_toffoli_per_pass': toffoli,
        'angles_toffoli_both_passes': 2 * toffoli,
        'seconds': round(time.time() - started, 1),
        'source_npz': str(sample), 'source_npz_sha256': sha256(sample),
        'submission_npz_sha256': sha256(output / 'submission.npz'),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--official-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.official_root, args.output), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
