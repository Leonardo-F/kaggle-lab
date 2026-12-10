"""Run the three local verifiers from the extracted competition data."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import importlib
import importlib.metadata
from inspect import Parameter, signature
import json
import math
from pathlib import Path
import platform
import sys

# Keep python algorithms/verify_official.py available alongside the shared CLI.
if not __package__ and str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from algorithms.submission import (
    TASKS, angle_paths, circuit_path, fingerprint, load_circuit, read_arrays, requested_tasks,
)


CHEMISTRY_SHOTS_PER_ADDRESS = 64


def _salt_arguments(api, salt: str) -> dict:
    if 'salt' in api.parameters or any(p.kind == Parameter.VAR_KEYWORD for p in api.parameters.values()):
        return {'salt': salt}
    if salt:
        raise ValueError('This verifier version does not support --salt')
    return {}


def _verify_chemistry(verify, folder: Path, paths: list[Path], npz: Path, api, kwargs: dict):
    arrays = read_arrays(npz)
    if 'shots_per_address' in api.parameters:
        directory_kwargs = {'shots_per_address': CHEMISTRY_SHOTS_PER_ADDRESS, **kwargs}
        try:
            api.bind(folder, **directory_kwargs)
        except TypeError:
            # The circuit-list API additionally requires the factorization and tree.
            pass
        else:
            return verify(folder, **directory_kwargs)

    tree = arrays.pop('tree_edges')
    circuits = [load_circuit(path, path.name) for path in paths]
    return verify(circuits, arrays, tree, **kwargs)


def verify(data_root: Path, submission: Path, task: str = 'all', salt: str = '', *,
           max_workers: int | None = None) -> dict:
    verifiers = (data_root / 'verifiers').resolve()
    requested = requested_tasks(task)
    stems = {key: 'verify' if key == 'dfthcsos' else f'verify_submission_{key}' for key in requested}
    if not all((verifiers / key / f'{stems[key]}.py').is_file() for key in requested):
        raise FileNotFoundError(
            'Official verifiers are missing. Point --data-root at the extracted competition data.'
        )
    if not submission.is_dir():
        raise FileNotFoundError('Submission directory is missing')

    import kickmix as km
    import numpy as np

    reports, files = {}, []
    import_roots = [str(verifiers), str(data_root.resolve())]
    sys.path[:0] = import_roots
    try:
        for key in requested:
            module = importlib.import_module(f'{key}.{stems[key]}')
            if not Path(module.__file__).resolve().is_relative_to(verifiers):
                raise ValueError(f'{key}: loaded verifier from a different data root')
            api = signature(module.verify)
            kwargs = _salt_arguments(api, salt)
            if key == 'dfthcsos':
                folder = submission / key
                paths = angle_paths(folder)
                npz = folder / 'submission.npz'
                report = _verify_chemistry(module.verify, folder, paths, npz, api, kwargs)
                files.extend([*paths, npz])
            else:
                path = circuit_path(submission, key)
                circuit = load_circuit(path, path.name)
                spec = (module.ProblemSpecInvSqrt.for_n_p(10) if key == 'invsqrt'
                        else module.ProblemSpecDQI.benchmark_instance())
                if max_workers is not None:
                    if 'max_workers' not in api.parameters:
                        raise ValueError(f'{key}: verifier does not support --max-workers')
                    kwargs['max_workers'] = max_workers
                report = module.verify(circuit, spec, **kwargs)
                files.append(path)
                del circuit
            if report.get('status', 'PASS') != 'PASS':
                raise ValueError(f'{key}: official verifier returned {report.get("status")!r}')
            cost = float(report['score'])
            if not math.isfinite(cost) or cost <= 0:
                raise ValueError(f'{key}: no finite positive official cost')
            reports[key] = report
            print(f'{key}: complete local task verification returned cost {cost}', flush=True)
    finally:
        for root in import_roots:
            sys.path.remove(root)
    return {
        'status': 'local-task-verifiers-passed', 'official_circuit_verified': True,
        'scope': list(requested), 'kaggle_scored': False,
        'note': 'Local task verifier results. Kaggle archive checks and private-salt scoring are separate.',
        'python': platform.python_version(), 'numpy': np.__version__,
        'kickmix_distribution': importlib.metadata.version('kickmix'),
        'kickmix_module_sha256': fingerprint(Path(km.__file__)),
        'salt': salt,
        'verifiers': {p.relative_to(verifiers).as_posix(): fingerprint(p)
                      for p in sorted(verifiers.rglob('*.py'))},
        'files': {p.relative_to(submission).as_posix(): fingerprint(p) for p in files},
        'results': reports,
    }


def add_arguments(parser: argparse.ArgumentParser):
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--submission', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--task', choices=['all', *TASKS], default='all')
    parser.add_argument('--salt', default='', help='Salt for local reproducibility')
    parser.add_argument('--max-workers', type=int, help='worker limit for Invsqrt and DQI')


def run(args: argparse.Namespace) -> int:
    try:
        with redirect_stdout(sys.stderr):
            if args.max_workers is not None and args.max_workers < 1:
                raise ValueError('--max-workers must be positive')
            report = verify(args.data_root, args.submission, args.task, args.salt,
                            max_workers=args.max_workers)
        code = 0
    except Exception as error:
        report = {
            'status': 'blocked-or-failed', 'official_circuit_verified': False, 'kaggle_scored': False,
            'error': f'{type(error).__name__}: {error}',
        }
        code = 2
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, default=str) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items()
                      if key not in ('results', 'files', 'verifiers')}, indent=2))
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_arguments(parser)
    raise SystemExit(run(parser.parse_args()))


if __name__ == '__main__':
    main()
