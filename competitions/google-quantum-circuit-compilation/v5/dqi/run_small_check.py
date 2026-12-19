"""Build the GF(16) prototype and run the unmodified official DQI verifier.

Reproduce from the competition directory::

    V5_OFFICIAL_ROOT=... PYTHONDONTWRITEBYTECODE=1 \
      /tmp/qcc-q1-venv/bin/python -B -m v5.dqi.run_small_check

Two independent checks are recorded:

1. The official verifier CLI on the small-domain parameter set with the full
   102,400-shot default budget for that set (``--m 15 --n 4 --degree 4``).
   Note: ``--num-shots 256`` cannot pass the official Clopper--Pearson gate at
   ``log2_delta=-128`` even with zero errors (its eps+ is 0.2929 >= 1/16);
   the minimum zero-error shot count is 1,375 (1,536 in multiples of 256).
2. ``verify(..., shots=...)`` over all 23,851 legal GF(16) error words with
   four deterministic random masks each (95,488 shots after padding to a
   multiple of 256).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

import numpy as np

from v5.spec import VERIFIER_SHA256, official_root

from .classical import phase_from_error, syndrome_from_error
from .field import BinaryField
from .numeric import gf16_patterns, load_official_verifier
from .small_circuit import M, N, DEGREE, R, _build, build_and_save, stats


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'


def circuit_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_official_cli(kmb_path: Path, num_shots: int = 102400,
                     max_workers: int = 4) -> tuple[dict, list[str]]:
    root = official_root()
    verifier = root / 'verifiers' / 'dqi' / 'verify_submission_dqi.py'
    digest = hashlib.sha256(verifier.read_bytes()).hexdigest()
    if digest != VERIFIER_SHA256['dqi']:
        raise RuntimeError(f'official verifier hash mismatch: {digest}')
    command = [
        sys.executable, '-B', str(verifier), str(kmb_path),
        '--m', str(M), '--n', str(N), '--degree', str(DEGREE),
        '--r', str(R), '--num-shots', str(num_shots),
        '--batch-size', '256', '--max-workers', str(max_workers),
    ]
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    done = subprocess.run(command, cwd=ROOT, env=env,
                          capture_output=True, text=True)
    try:
        report = json.loads(done.stdout)
    except json.JSONDecodeError:
        report = {'status': 'FAIL', 'stdout_tail': done.stdout[-2000:],
                  'stderr_tail': done.stderr[-2000:]}
    report['_exit_code'] = done.returncode
    report['_verifier_sha256'] = digest
    report['_command'] = command
    return report, command


def exhaustive_shots(masks_per_pattern: int = 4,
                     seed: int = 20261220) -> tuple:
    """All legal GF(16) error words x deterministic masks, padded to /256."""
    gf = BinaryField(4)
    patterns = gf16_patterns()
    rng = random.Random(seed)
    syndromes, masks, phases = [], [], []
    for error in patterns:
        syndrome = syndrome_from_error(error, 4, gf)
        for _ in range(masks_per_pattern):
            mask = [rng.randrange(16) for _ in range(15)]
            syndromes.append(syndrome)
            masks.append(mask)
            phases.append(phase_from_error(error, mask))
    total = len(syndromes)
    padding = (-total) % 256
    syndromes += syndromes[:padding]
    masks += masks[:padding]
    phases += phases[:padding]
    return (np.asarray(syndromes, dtype=np.int64),
            np.asarray(masks, dtype=np.int64),
            np.asarray(phases, dtype=bool),
            total, padding)


def run_exhaustive_verify(kmb_path: Path, masks_per_pattern: int = 4,
                          seed: int = 20261220, max_workers: int = 4) -> dict:
    import kickmix as km

    module, _, _ = load_official_verifier()
    circuit = km.Circuit.from_file(kmb_path, format='kmb')
    syndromes, masks, phases, unpadded, padding = exhaustive_shots(
        masks_per_pattern, seed)
    spec = module.ProblemSpecDQI(
        m=M, n=N, degree=DEGREE, r=R, num_shots=len(syndromes))
    report = module.verify(
        circuit, spec,
        shots=(syndromes, masks, phases),
        batch_size=256, max_workers=max_workers,
    )
    keep = [
        'status', 'verified_shots', 'value_errors', 'phase_errors',
        'empirical_error_rate', 'effective_error_rate', 'repetition_factor',
        'toffoli_count', 'max_toffoli_count', 'num_qubits', 'num_bits',
        'reaction_depth', 'num_ops', 'circuit_sha256',
    ]
    return {
        'masks_per_pattern': masks_per_pattern,
        'seed': seed,
        'legal_error_patterns': unpadded // masks_per_pattern,
        'unpadded_shots': unpadded,
        'padding_shots': padding,
        'shots': len(syndromes),
        'report': {key: report.get(key) for key in keep},
        'all_pass': (report.get('status') == 'PASS' and
                     report.get('value_errors') == 0 and
                     report.get('phase_errors') == 0),
    }


def gate_breakdown() -> dict:
    """Analytic Toffoli-count breakdown for the built GF(16) circuit."""
    parts = {
        'seven_gf16_multiplications_7x9': 63,
        'one_inverse_with_scaffold': 18,
        'zero_flag_two_flip_if_equal_2x4': 8,
        'weight_one_branch_two_arrays_fwd_and_rev_4x4': 16,
        'chien_root_tests_2x15x4': 120,
    }
    return {'parts': parts, 'total': sum(parts.values()),
            'readout_per_position': 8}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=RESULTS)
    parser.add_argument('--num-shots', type=int, default=102400)
    parser.add_argument('--max-workers', type=int, default=4)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    start = time.time()
    kmb_path = args.output_dir / 'small_gf16_v1.kmb'
    built = build_and_save(kmb_path)
    circuit_hash = circuit_sha256(kmb_path)
    # Rebuild to attach a deterministic hash and validate the analytic breakdown.
    circuit = _build()
    built_stats = stats(circuit)
    breakdown = gate_breakdown()
    if breakdown['total'] != built_stats['toffoli_like']:
        raise AssertionError(
            f'gate breakdown {breakdown["total"]} != measured {built_stats["toffoli_like"]}')

    cli_report, command = run_official_cli(
        kmb_path, num_shots=args.num_shots, max_workers=args.max_workers)
    (args.output_dir / 'small_gf16_official_cli.json').write_text(
        json.dumps(cli_report, indent=2) + '\n', encoding='utf-8')

    exhaustive = run_exhaustive_verify(
        kmb_path, masks_per_pattern=4, max_workers=args.max_workers)
    (args.output_dir / 'small_gf16_exhaustive.json').write_text(
        json.dumps(exhaustive, indent=2) + '\n', encoding='utf-8')

    summary = {
        'generated_by': 'v5/dqi/run_small_check.py',
        'runtime_seconds': round(time.time() - start, 2),
        'circuit': {
            'path': str(kmb_path),
            'sha256': circuit_hash,
            'qubits': built_stats['qubits'],
            'bits': built_stats['bits'],
            'toffoli_like': built_stats['toffoli_like'],
            'num_ops': built_stats['num_ops'],
            'readout_toffoli_per_position': built_stats['readout_toffoli_per_position'],
            'gate_breakdown': breakdown,
        },
        'official_cli': {
            'command': command,
            'status': cli_report.get('status'),
            'verified_shots': cli_report.get('verified_shots'),
            'value_errors': cli_report.get('value_errors'),
            'phase_errors': cli_report.get('phase_errors'),
            'effective_error_rate': cli_report.get('effective_error_rate'),
            'repetition_factor': cli_report.get('repetition_factor'),
            'toffoli_count': cli_report.get('toffoli_count'),
            'num_qubits': cli_report.get('num_qubits'),
            'circuit_sha256': cli_report.get('circuit_sha256'),
        },
        'exhaustive_official_verify': exhaustive,
        'gates': {
            'small_domain_gate_Q_le_64': built_stats['qubits'] <= 64,
            'small_domain_gate_readout_le_15_T_per_position':
                built_stats['readout_toffoli_per_position'] <= 15,
            'small_domain_gate_zero_errors': (
                cli_report.get('value_errors') == 0 and
                cli_report.get('phase_errors') == 0 and
                exhaustive['all_pass']),
        },
    }
    (args.output_dir / 'small_gf16_results.json').write_text(
        json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'summary': str(args.output_dir / 'small_gf16_results.json'),
        'circuit': summary['circuit'],
        'official_cli': summary['official_cli'],
        'exhaustive_all_pass': exhaustive['all_pass'],
        'exhaustive_shots': exhaustive['shots'],
        'gates': summary['gates'],
        'runtime_seconds': summary['runtime_seconds'],
    }, indent=2))


if __name__ == '__main__':
    main()
