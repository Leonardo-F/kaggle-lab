"""Build the 11-bit DFTHCSOS candidate (J=3, low=6, bank=4, shared-low).

Input: ``results/quant11_candidate.npz`` produced by the 11-bit numerical
probe.  It contains the six submitted arrays plus its 11-bit ``angle_words``.
The coefficient arrays are float32-rounded versions of the fitted 11-bit
candidate; the table is the optimized 3,976 x 75 11-bit integer table.

Loader: 25 ANGLE circuits, batch_size J=3, brot=11, low_bits=6, bank_bits=4,
shared_high=False; max width 127 qubits.  Projected T/Q/lambda_eff are
recorded by the build JSON; the official verifier receipts stay authoritative.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from v5.dfthcsos.loader import compile_xor_table, split_batches

BATCH_WIDTH = 3
BROT = 11
LOW_BITS = 6
BANK_BITS = 4
SHARED_HIGH = False
SIX_KEYS = ('U', 'W', 'H2_I', 'H1_I', 'Hsym_lower', 'tree_edges')


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(candidate_npz: Path, output: Path) -> dict:
    source = np.load(candidate_npz, allow_pickle=False)
    words = np.array(source['angle_words'])
    if words.shape != (3976, 75) or words.min() < 0 or words.max() >= 1 << BROT:
        raise ValueError(f'unexpected 11-bit table {words.shape}')
    arrays = {key: np.array(source[key]) for key in SIX_KEYS}
    deltas = split_batches(words, BATCH_WIDTH)
    output.mkdir(parents=True, exist_ok=True)
    toffoli = 0
    qubit_max = 0
    started = time.time()
    for index, delta in enumerate(deltas):
        circuit = compile_xor_table(
            delta, bits=BROT, low_bits=LOW_BITS, bank_bits=BANK_BITS,
            shared_high=SHARED_HIGH,
        )
        circuit.to_file(output / f'angle_k_{index}.kmb', format='kmb')
        stats = circuit.operation_statistics()
        toffoli += int(stats.num_toffoli_like)
        qubit_max = max(qubit_max, circuit.num_qubits)
    np.savez_compressed(output / 'submission.npz', **arrays)
    return {
        'status': 'built', 'output': str(output),
        'num_circuits': len(deltas), 'batch_size_J': BATCH_WIDTH,
        'brot': BROT, 'low_bits': LOW_BITS, 'bank_bits': BANK_BITS,
        'shared_high': SHARED_HIGH, 'angle_qubits_max': qubit_max,
        'angles_toffoli_per_pass': toffoli,
        'angles_toffoli_both_passes': 2 * toffoli,
        'heuristic_toffoli': 13457,
        'T_total_projected': 13457 + 2 * toffoli,
        'Q_total_projected': 90 + BATCH_WIDTH * BROT + 544,
        'seconds': round(time.time() - started, 1),
        'source_npz': str(candidate_npz),
        'source_npz_sha256': sha256(candidate_npz),
        'submission_npz_sha256': sha256(output / 'submission.npz'),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate-npz', type=Path,
                        default=Path('v5/dfthcsos/results/quant11_candidate.npz'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.candidate_npz, args.output), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
