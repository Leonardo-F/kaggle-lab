"""Subprocess wrappers around the unmodified official VQCC verifiers."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

from v5.spec import INVSQRT, check_verifier_hashes


def _base_env() -> dict:
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    return env


def run_invsqrt(circuit: Path, data_root: Path, *, shots_per_x: int = 64,
                batch_size: int = 256, max_workers: int | None = None,
                salt: str = '', seed: int | None = None,
                timeout: float | None = None) -> dict:
    """Run ``verifiers/invsqrt/verify_submission_invsqrt.py`` and parse its JSON."""
    data_root = Path(data_root).resolve()
    hashes = check_verifier_hashes(data_root)
    if not hashes['invsqrt']['matches']:
        raise RuntimeError(f'official invsqrt verifier hash mismatch: {hashes["invsqrt"]}')
    script = data_root / 'verifiers' / 'invsqrt' / 'verify_submission_invsqrt.py'
    command = [sys.executable, str(script), str(Path(circuit).resolve()),
               '--shots-per-x', str(shots_per_x), '--batch-size', str(batch_size),
               '--salt', salt]
    if max_workers is not None:
        command += ['--max-workers', str(max_workers)]
    if seed is not None:
        command += ['--seed', str(seed)]
    done = subprocess.run(command, cwd=script.parent.parent, env=_base_env(),
                          capture_output=True, text=True, timeout=timeout)
    try:
        report = json.loads(done.stdout)
    except json.JSONDecodeError:
        report = {'status': 'FAIL', 'error': done.stdout[-2000:] + done.stderr[-2000:]}
    report['_exit_code'] = done.returncode
    report['_command'] = command
    return report


def invsqrt_spec() -> dict:
    return dict(INVSQRT)


def run_dfthcsos(directory: Path, data_root: Path, *,
                 shots_per_address: int = 64, salt: str = '',
                 timeout: float | None = None) -> dict:
    """Run ``verifiers/dfthcsos/verify.py`` on a submission directory."""
    data_root = Path(data_root).resolve()
    hashes = check_verifier_hashes(data_root)
    if not hashes['dfthcsos']['matches']:
        raise RuntimeError(f'official dfthcsos verifier hash mismatch: {hashes["dfthcsos"]}')
    script = data_root / 'verifiers' / 'dfthcsos' / 'verify.py'
    command = [sys.executable, str(script), str(Path(directory).resolve()),
               '--shots-per-address', str(shots_per_address), '--salt', salt]
    done = subprocess.run(command, cwd=script.parent.parent, env=_base_env(),
                          capture_output=True, text=True, timeout=timeout)
    try:
        report = json.loads(done.stdout)
    except json.JSONDecodeError:
        report = {'status': 'FAIL', 'error': done.stdout[-2000:] + done.stderr[-2000:]}
    report['_exit_code'] = done.returncode
    report['_command'] = command
    return report


def run_dqi(circuit: Path, data_root: Path, *, num_shots: int = 102_400,
            batch_size: int = 256, max_workers: int = 4,
            salt: str = '', seed: int | None = None,
            timeout: float | None = None) -> dict:
    """Run ``verifiers/dqi/verify_submission_dqi.py`` on a circuit."""
    data_root = Path(data_root).resolve()
    hashes = check_verifier_hashes(data_root)
    if not hashes['dqi']['matches']:
        raise RuntimeError(f'official dqi verifier hash mismatch: {hashes["dqi"]}')
    script = data_root / 'verifiers' / 'dqi' / 'verify_submission_dqi.py'
    command = [sys.executable, str(script), str(Path(circuit).resolve()),
               '--num-shots', str(num_shots), '--batch-size', str(batch_size),
               '--max-workers', str(max_workers), '--salt', salt]
    if seed is not None:
        command += ['--seed', str(seed)]
    done = subprocess.run(command, cwd=script.parent.parent, env=_base_env(),
                          capture_output=True, text=True, timeout=timeout)
    try:
        report = json.loads(done.stdout)
    except json.JSONDecodeError:
        report = {'status': 'FAIL', 'error': done.stdout[-2000:] + done.stderr[-2000:]}
    report['_exit_code'] = done.returncode
    report['_command'] = command
    return report
