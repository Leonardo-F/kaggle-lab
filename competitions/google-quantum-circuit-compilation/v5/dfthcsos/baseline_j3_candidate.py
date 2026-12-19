"""Build the 12-bit baseline-table candidate with the J=3 XOR loader.

This keeps the official baseline's six factorization/tree arrays and its
12-bit angle table unchanged.  Only the loader batch size and bank split
change relative to ``baseline_candidate.py``: J=3 words per circuit, low=3,
bank=6, shared-high decoder.  The resulting 25 ANGLE circuits use at most 123
qubits; the projected official score is 2.4753788579e9 (Q=670, T=74,939).

This is a numerical-cost candidate, not a new factorization: error_1/error_2,
Lambda, E_gap and lambda_eff are exactly those of the official baseline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from v5.dfthcsos.loader import (ANGLE_SHAPE, SIX_KEYS, compile_xor_table,
                                split_batches)

BATCH_WIDTH = 3
LOW_BITS = 3
BANK_BITS = 6
SHARED_HIGH = True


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
        circuit = compile_xor_table(
            delta, bits=12, low_bits=LOW_BITS, bank_bits=BANK_BITS,
            shared_high=SHARED_HIGH,
        )
        circuit.to_file(output / f'angle_k_{index}.kmb', format='kmb')
        stats = circuit.operation_statistics()
        toffoli += int(stats.num_toffoli_like)
        qubit_max = max(qubit_max, circuit.num_qubits)
    np.savez_compressed(output / 'submission.npz', **arrays)
    return {
        'status': 'built', 'output': str(output),
        'num_circuits': len(deltas), 'batch_width': BATCH_WIDTH,
        'batch_size_J': BATCH_WIDTH, 'brot': 12,
        'low_bits': LOW_BITS, 'bank_bits': BANK_BITS,
        'shared_high': SHARED_HIGH,
        'angle_bits': 12, 'angle_qubits_max': qubit_max,
        'angles_toffoli_per_pass': toffoli,
        'angles_toffoli_both_passes': 2 * toffoli,
        'heuristic_toffoli': 13757,
        'T_total_projected': 13757 + 2 * toffoli,
        'Q_total_projected': 90 + BATCH_WIDTH * 12 + 544,
        'score_projected_at_baseline_lambda': 49.30136925057438 * (13757 + 2 * toffoli) * (90 + BATCH_WIDTH * 12 + 544),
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
