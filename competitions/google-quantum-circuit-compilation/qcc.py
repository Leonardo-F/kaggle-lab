"""Build, check, verify and package V2.10 Pilot or inspect a local submission."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from algorithms import submission, verify_official
from algorithms.cost_model import overall_score


def build(output: Path, task: str, chemistry_angles: Path | None, pilot_archive: Path | None) -> dict:
    tasks = submission.requested_tasks(task)
    if pilot_archive is None and 'dfthcsos' in tasks and chemistry_angles is None:
        raise ValueError('DFTHCSOS source build requires --chemistry-angles')
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.qcc-build-', dir=output.parent) as scratch:
        staged = Path(scratch) / 'submission'
        staged.mkdir()
        if pilot_archive:
            submission.restore_pilot(pilot_archive, staged, tasks)
        else:
            if 'invsqrt' in tasks:
                from algorithms.invsqrt_pilot import build_pilot
                build_pilot(staged / 'invsqrt.kmb')
            if 'dqi' in tasks:
                from algorithms.dqi import build_pilot
                build_pilot(staged / 'dqi.kmb')
            if 'dfthcsos' in tasks:
                from algorithms.chemistry_pilot import build_pilot
                build_pilot(chemistry_angles, staged / 'dfthcsos')
        receipt = submission.check(staged, tasks)
        submission.require_pilot(receipt['members'], tasks)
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('baseline', help='show frozen versions, evidence and Pilot hashes')

    builder = commands.add_parser('build', help='generate the Pilot or unpack an owned Pilot ZIP')
    builder.add_argument('--output', type=Path, required=True)
    builder.add_argument('--task', choices=['all', *submission.TASKS], default='all')
    inputs = builder.add_mutually_exclusive_group()
    inputs.add_argument('--chemistry-angles', type=Path, help='private V2.8 angle checkpoint')
    inputs.add_argument('--pilot-archive', type=Path, help='restore from a local Pilot ZIP')

    checker = commands.add_parser('check', help='check file layout, arrays and hashes')
    checker.add_argument('--submission', type=Path, required=True, help='submission directory or ZIP')
    checker.add_argument('--task', choices=['all', *submission.TASKS], default='all')
    checker.add_argument('--sdk', action='store_true', help='parse circuits with Kickmix')
    checker.add_argument('--pilot', action='store_true', help='require the frozen Pilot hashes')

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
            report = build(args.output, args.task, args.chemistry_angles, args.pilot_archive)
        elif args.command == 'check':
            tasks = submission.requested_tasks(args.task)
            report = submission.check(args.submission, tasks, sdk=args.sdk)
            if args.pilot:
                submission.require_pilot(report['members'], tasks)
        elif args.command == 'verify':
            return verify_official.run(args)
        else:
            report = submission.pack(args.submission, args.output, pilot=args.pilot)
    except (ImportError, OSError, RuntimeError, ValueError, zipfile.BadZipFile) as error:
        print(f'{type(error).__name__}: {error}', file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
