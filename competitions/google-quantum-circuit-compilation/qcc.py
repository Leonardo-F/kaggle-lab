"""Build, check, verify, score and package stable or local research circuits."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
import sys
import tempfile
import zipfile

from algorithms import submission, verify_official
from algorithms.cost_model import overall_score


def build(
    output: Path, task: str, chemistry_angles: Path | None, pilot_archive: Path | None,
    *, profile: str = 'pilot', reuse_pilot: Path | None = None,
) -> dict:
    tasks = submission.requested_tasks(task)
    if pilot_archive and (profile != 'pilot' or reuse_pilot):
        raise ValueError('--pilot-archive restores the Pilot profile only')
    if pilot_archive is None and 'dfthcsos' in tasks and chemistry_angles is None:
        raise ValueError('DFTHCSOS source build requires --chemistry-angles')
    if reuse_pilot and not reuse_pilot.is_dir():
        raise FileNotFoundError(f'Pilot directory is missing: {reuse_pilot}')
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.qcc-build-', dir=output.parent) as scratch:
        staged = Path(scratch) / 'submission'
        staged.mkdir()
        if pilot_archive:
            submission.restore_pilot(pilot_archive, staged, tasks)
        else:
            for key in tasks:
                if key == 'dfthcsos':
                    if profile == 'v37':
                        from algorithms.chemistry_research.loader import build as build_chemistry
                    else:
                        from algorithms.chemistry_pilot import build_pilot as build_chemistry
                    build_chemistry(chemistry_angles, staged / key)
                elif reuse_pilot:
                    path = submission.circuit_path(reuse_pilot, key)
                    shutil.copyfile(path, staged / path.name)
                elif key == 'invsqrt':
                    from algorithms.invsqrt_pilot import build_pilot
                    build_pilot(staged / 'invsqrt.kmb')
                else:
                    from algorithms.dqi import build_pilot
                    build_pilot(staged / 'dqi.kmb')
        receipt = submission.check(staged, tasks)
        if profile == 'pilot':
            submission.require_pilot(receipt['members'], tasks)
        else:
            stable = tuple(key for key in tasks if key != 'dfthcsos')
            files = {name: digest for name, digest in receipt['members'].items() if '/' not in name}
            submission.require_pilot(files, stable)
            receipt['profile'] = profile
        output.mkdir()
        try:
            staged.replace(output)
        except OSError:
            output.rmdir()
            raise
    receipt.pop('circuits')
    receipt.update(status='restored' if pilot_archive else 'built', output=str(output))
    return receipt


def baseline() -> dict:
    manifest = submission.pilot_manifest()
    record = manifest['local']
    record['predicted_total'] = overall_score(record['reference_costs'], record['costs'])
    return manifest


def score(paths: list[Path]) -> dict:
    """Combine task costs while retaining each receipt's verification scope."""
    records = {}
    for path in paths:
        receipt = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(receipt, dict) or receipt.get('kaggle_scored') is not False:
            raise ValueError(f'{path.name}: expected a local verifier receipt')
        results = receipt.get('results')
        if not isinstance(results, dict) or not results:
            raise ValueError(f'{path.name}: missing task results')
        segmented = receipt.get('status') == 'PASS_SEGMENTED'
        if segmented:
            if set(results) != {'dqi'}:
                raise ValueError(f'{path.name}: invalid segmented receipt scope')
        elif (receipt.get('status') != 'local-task-verifiers-passed'
              or receipt.get('official_circuit_verified') is not True
              or receipt.get('scope') != list(results)
              or not isinstance(receipt.get('files'), dict)
              or not isinstance(receipt.get('verifiers'), dict)):
            raise ValueError(f'{path.name}: expected a successful original verifier receipt')

        for task, result in results.items():
            if (task not in submission.TASKS or task in records
                    or not isinstance(result, dict) or result.get('status') != 'PASS'):
                raise ValueError(f'{path.name}: invalid or duplicate result for {task}')
            shots = result.get('verified_shots')
            cost = result.get('score')
            if type(shots) is not int or shots <= 0 or type(cost) not in (int, float):
                raise ValueError(f'{path.name}: invalid cost or verified-shot count for {task}')
            if segmented:
                files = {'dqi.kmb': result.get('circuit_sha256')}
                if shots != 102400 or result.get('expected_shots') != shots:
                    raise ValueError(f'{path.name}: incomplete segmented DQI budget')
                verifiers = {'dqi': result.get('verifier_sha256')}
                salt = result.get('salt')
            else:
                files = {name: digest for name, digest in receipt['files'].items()
                         if name.startswith(task + '/') or Path(name).stem == task}
                verifiers = {name: digest for name, digest in receipt['verifiers'].items()
                             if name.startswith(task + '/')}
                salt = receipt.get('salt')
            if (not files or not verifiers or not isinstance(salt, str)
                    or any(not isinstance(digest, str) or len(digest) != 64
                           or any(c not in '0123456789abcdef' for c in digest)
                           for digest in (*files.values(), *verifiers.values()))):
                raise ValueError(f'{path.name}: missing input, salt or verifier fingerprint for {task}')
            records[task] = {
                'cost': float(cost), 'verified_shots': shots, 'report': str(path),
                'method': result.get('method', 'original verifier'),
                'salt': salt, 'files': files, 'verifiers': verifiers,
            }
    references = submission.pilot_manifest()['local']['reference_costs']
    return {
        'status': 'local-aggregate', 'kaggle_scored': False,
        'score': overall_score(references, {key: value['cost'] for key, value in records.items()}),
        'tasks': records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('baseline', help='show frozen versions, evidence and Pilot hashes')

    builder = commands.add_parser('build', help='generate the Pilot or unpack an owned Pilot ZIP')
    builder.add_argument('--output', type=Path, required=True)
    builder.add_argument('--task', choices=['all', *submission.TASKS], default='all')
    inputs = builder.add_mutually_exclusive_group()
    inputs.add_argument('--chemistry-angles', type=Path, help='local V2.8 or V3.7 angle checkpoint for the selected profile')
    inputs.add_argument('--pilot-archive', type=Path, help='restore from a local Pilot ZIP')
    builder.add_argument('--profile', choices=['pilot', 'v37'], default='pilot',
                         help='stable Pilot by default; V3.7 changes chemistry only')
    builder.add_argument('--reuse-pilot', type=Path,
                         help='copy selected Invsqrt/DQI files from a local Pilot directory and check their hashes')

    checker = commands.add_parser('check', help='check file layout, arrays and hashes')
    checker.add_argument('--submission', type=Path, required=True, help='submission directory or ZIP')
    checker.add_argument('--task', choices=['all', *submission.TASKS], default='all')
    checker.add_argument('--sdk', action='store_true', help='parse circuits with Kickmix')
    checker.add_argument('--pilot', action='store_true', help='require the frozen Pilot hashes')

    checker.add_argument('--resources', action='store_true',
                         help='include static Kickmix gate counts and width')

    benchmark = commands.add_parser('benchmark', help='run isolated local reference and research audits')
    from benchmarking import cli as benchmark_cli

    benchmark_cli.add_arguments(benchmark)

    scorer = commands.add_parser('score', help='calculate a local aggregate from task verifier receipts')
    scorer.add_argument('--report', type=Path, nargs='+', required=True)

    verifier = commands.add_parser('verify', help='run the extracted official local task verifiers')
    verify_official.add_arguments(verifier)

    packer = commands.add_parser('pack', help='write the competition ZIP layout')
    packer.add_argument('--submission', type=Path, required=True, help='complete submission directory')
    packer.add_argument('--output', type=Path, required=True)
    packer.add_argument('--pilot', action='store_true', help='require the frozen Pilot hashes')

    args = parser.parse_args()
    try:
        if args.command == 'baseline':
            report = baseline()
        elif args.command == 'build':
            report = build(args.output, args.task, args.chemistry_angles, args.pilot_archive,
                           profile=args.profile, reuse_pilot=args.reuse_pilot)
        elif args.command == 'check':
            tasks = submission.requested_tasks(args.task)
            report = submission.check(args.submission, tasks, sdk=args.sdk,
                                      resources=args.resources)
            if args.pilot:
                submission.require_pilot(report['members'], tasks)
        elif args.command == 'benchmark':
            report = benchmark_cli.run(args)
        elif args.command == 'score':
            report = score(args.report)
        elif args.command == 'verify':
            return verify_official.run(args)
        else:
            report = submission.pack(args.submission, args.output, pilot=args.pilot)
    except (ImportError, OSError, RuntimeError, ValueError, zipfile.BadZipFile) as error:
        print(f'{type(error).__name__}: {error}', file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if args.command == 'benchmark' and str(report.get('status', '')).startswith('FAIL') else 0


if __name__ == '__main__':
    raise SystemExit(main())
