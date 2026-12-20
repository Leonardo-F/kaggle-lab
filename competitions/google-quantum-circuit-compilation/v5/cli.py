"""V5 clean-room runtime entry: build, verify, score and gate.

Examples (run from the competition directory)::

    python -m v5.cli gate
    python -m v5.cli build --task invsqrt --output /tmp/v5-submission
    python -m v5.cli build --task dfthcsos --output /tmp/v5-submission
    python -m v5.cli verify --task invsqrt --submission /tmp/v5-submission \
        --data-root "$V5_OFFICIAL_ROOT" --report-dir /tmp/v5-reports

``build`` produces the official submission layout (``invsqrt.kmb``,
``dqi.kmb``, ``dfthcsos/angle_k_*.kmb`` + ``submission.npz``) from the
committed V5 sources; ``verify`` runs the unmodified official verifier and
saves its JSON receipt; ``score``/``gate`` re-read receipts and recompute the
local geometric-mean score.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

from v5 import gate as gate_module


TASKS = ('invsqrt', 'dqi', 'dfthcsos')
PACKAGE_DIR = Path(__file__).resolve().parent
DFTHCSOS_CANDIDATE = PACKAGE_DIR / 'dfthcsos' / 'results' / 'quant11_candidate.npz'


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_invsqrt(output_dir: Path) -> dict:
    """Write ``<output_dir>/invsqrt.kmb`` from ``circuit_v5.build_full``."""
    from v5.invsqrt.circuit_v5 import build_full

    target = Path(output_dir) / 'invsqrt.kmb'
    if target.exists():
        raise FileExistsError(f'{target} already exists')
    target.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    circuit = build_full()
    circuit.to_file(target, format='kmb')
    return {
        'task': 'invsqrt', 'status': 'built', 'path': str(target),
        'sha256': sha256(target), 'qubits': circuit.num_qubits,
        'toffoli_like_static': int(circuit.operation_statistics().num_toffoli_like),
        'seconds': round(time.time() - started, 2),
    }


def build_dfthcsos(output_dir: Path, candidate_npz: Path | None = None) -> dict:
    """Write the 11-bit DFTHCSOS candidate under ``<output_dir>/dfthcsos``."""
    from v5.dfthcsos.quant11_candidate import build

    target = Path(output_dir) / 'dfthcsos'
    if target.exists():
        raise FileExistsError(f'{target} already exists')
    candidate = Path(candidate_npz) if candidate_npz else DFTHCSOS_CANDIDATE
    info = build(candidate, target)
    info['task'] = 'dfthcsos'
    return info


def build_dqi(output_dir: Path) -> dict:
    """Write ``<output_dir>/dqi.kmb`` (full-size historical-structure baseline).

    This is the large (~543 MB, several minutes) DQI candidate: a port of the
    historical Schur front-end + old readout.  It is the accepted DQI control
    baseline, not the unimplemented half-Euclid readout.
    """
    from v5.dqi.fullsize_frontend import build_full_baseline

    target = Path(output_dir) / 'dqi.kmb'
    if target.exists():
        raise FileExistsError(f'{target} already exists')
    target.parent.mkdir(parents=True, exist_ok=True)
    info = build_full_baseline(target)
    info['task'] = 'dqi'
    info['sha256'] = sha256(target)
    return info


def build_task(task: str, output_dir: Path, *,
               candidate_npz: Path | None = None) -> dict:
    if task == 'invsqrt':
        return build_invsqrt(output_dir)
    if task == 'dfthcsos':
        return build_dfthcsos(output_dir, candidate_npz)
    if task == 'dqi':
        return build_dqi(output_dir)
    raise ValueError(f'unknown task {task!r}')


def verify_task(task: str, submission: Path, data_root: Path, *,
                report_dir: Path | None = None, shots: int | None = None,
                workers: int = 8, salt: str = '') -> dict:
    """Run one official verifier on a submission directory and optionally save."""
    from v5.common.official import run_dfthcsos, run_dqi, run_invsqrt

    submission = Path(submission)
    data_root = Path(data_root)
    if task == 'invsqrt':
        total = (shots or 64) * 3_133_452
        batch = 256 if total % 256 == 0 else math.gcd(256, total)
        report = run_invsqrt(submission / 'invsqrt.kmb', data_root,
                             shots_per_x=shots or 64, batch_size=batch,
                             max_workers=workers, salt=salt)
    elif task == 'dqi':
        total = shots or 102_400
        batch = 256 if total % 256 == 0 else math.gcd(256, total)
        report = run_dqi(submission / 'dqi.kmb', data_root,
                         num_shots=total, batch_size=batch,
                         max_workers=workers, salt=salt)
    elif task == 'dfthcsos':
        report = run_dfthcsos(submission / 'dfthcsos', data_root,
                              shots_per_address=shots or 64, salt=salt)
    else:
        raise ValueError(f'unknown task {task!r}')
    if report_dir is not None:
        report_dir = Path(report_dir)
        report_dir.mkdir(parents=True, exist_ok=True)
        path = report_dir / f'{task}_verify.json'
        path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def _receipt_paths(args: argparse.Namespace) -> dict[str, Path]:
    defaults = gate_module.DEFAULT_RECEIPTS
    return {
        'invsqrt': Path(args.invsqrt) if args.invsqrt else defaults['invsqrt'],
        'dqi': Path(args.dqi) if args.dqi else defaults['dqi'],
        'dfthcsos': Path(args.dfthcsos) if args.dfthcsos else defaults['dfthcsos'],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='python -m v5.cli', description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)

    p_build = sub.add_parser('build', help='build V5 candidate circuits')
    p_build.add_argument('--task', choices=(*TASKS, 'all'), default='invsqrt')
    p_build.add_argument('--output', type=Path, required=True,
                         help='submission directory to create')
    p_build.add_argument('--candidate-npz', type=Path, default=None,
                         help='DFTHCSOS candidate arrays (default: quant11_candidate.npz)')

    p_verify = sub.add_parser('verify', help='run original verifiers and save receipts')
    p_verify.add_argument('--task', choices=(*TASKS, 'all'), default='all')
    p_verify.add_argument('--submission', type=Path, required=True)
    p_verify.add_argument('--data-root', type=Path,
                          default=Path(os.environ.get('V5_OFFICIAL_ROOT', 'official')))
    p_verify.add_argument('--report-dir', type=Path, default=None)
    p_verify.add_argument('--shots', type=int, default=None,
                          help='override default shots (quick smoke check only)')
    p_verify.add_argument('--workers', type=int, default=8)
    p_verify.add_argument('--salt', default='')

    for name, help_text in (
            ('score', 'validate receipts and print the overall score'),
            ('gate', 'like score, but exit non-zero unless the gate is passed')):
        p = sub.add_parser(name, help=help_text)
        p.add_argument('--invsqrt', type=Path)
        p.add_argument('--dqi', type=Path)
        p.add_argument('--dfthcsos', type=Path)
        p.add_argument('--output', type=Path)

    args = parser.parse_args(argv)

    if args.command == 'build':
        tasks = TASKS if args.task == 'all' else (args.task,)
        results = []
        for task in tasks:
            results.append(build_task(task, args.output, candidate_npz=args.candidate_npz))
        print(json.dumps(results, indent=2))
        return 0

    if args.command == 'verify':
        tasks = TASKS if args.task == 'all' else (args.task,)
        reports = {}
        for task in tasks:
            reports[task] = verify_task(
                task, args.submission, args.data_root, report_dir=args.report_dir,
                shots=args.shots, workers=args.workers, salt=args.salt)
        print(json.dumps({task: {k: report.get(k) for k in
                                 ('status', 'score', 'verified_shots', 'num_qubits',
                                  'toffoli_count', 'error')}
                          for task, report in reports.items()}, indent=2))
        return 0

    # score / gate
    report = gate_module.evaluate(_receipt_paths(args))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    if args.command == 'gate':
        return 0 if report['gate_passed'] else 1
    return 0 if not report['failures'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
