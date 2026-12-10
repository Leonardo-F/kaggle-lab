"""Shared qcc.py entry point for local benchmark and audit commands."""

import argparse
import json
from pathlib import Path

from . import public


def _reference_arguments(parser):
    parser.add_argument("--submission", type=Path, required=True, help="Local public V53 files")
    parser.add_argument("--receipt", type=Path, required=True, help="Original author receipt.txt")


def _check(args):
    return public.check_reference(args.submission, args.receipt)


def _verify(args):
    return public.verify_reference(args.data_root, args.submission, args.receipt,
                                   args.task, max_workers=args.max_workers)


def _compare(args):
    reference = _check(args)
    return public.compare_results(reference, [
        json.loads(path.read_text(encoding="utf-8")) for path in args.report
    ])


def _structure(args):
    from .chemistry import structure

    return structure(args.checkpoint, args.bits)


def _precision(args):
    from .chemistry import precision

    return precision(args.data_root, args.checkpoint, args.bits, args.precisions)


def _dead_angles(args):
    from .chemistry import dead_angles

    return dead_angles(args.checkpoint, args.bits)


def _spectrum(args):
    from .spectrum import spectrum

    return spectrum(args.data_root, args.threshold)


def add_arguments(parser: argparse.ArgumentParser):
    from . import dqi

    commands = parser.add_subparsers(dest="benchmark_command", required=True)
    check = commands.add_parser("check", help="Check all 18 public V53 hashes and the author's receipt")
    _reference_arguments(check)
    check.set_defaults(handler=_check)

    verify = commands.add_parser("verify", help="Run the original public V53 Invsqrt and chemistry verifiers")
    _reference_arguments(verify)
    verify.add_argument("--data-root", type=Path, required=True)
    verify.add_argument("--task", choices=["all", "invsqrt", "dfthcsos"], default="all")
    verify.add_argument("--max-workers", type=int, help="Worker limit for Invsqrt")
    verify.set_defaults(handler=_verify)

    compare = commands.add_parser("compare", help="Compare matching full-budget reports to the author receipt")
    _reference_arguments(compare)
    compare.add_argument("--report", type=Path, nargs="+", required=True)
    compare.set_defaults(handler=_compare)

    structure = commands.add_parser("structure", help="Audit a stored chemistry angle/weight checkpoint")
    structure.add_argument("--checkpoint", type=Path, required=True)
    structure.add_argument("--bits", type=int, required=True)
    structure.set_defaults(handler=_structure)

    precision = commands.add_parser("precision", help="Evaluate angle rounding on frozen weights")
    precision.add_argument("--data-root", type=Path, required=True)
    precision.add_argument("--checkpoint", type=Path, required=True)
    precision.add_argument("--bits", type=int, required=True, help="Original angle precision")
    precision.add_argument("--precisions", type=int, nargs="+", required=True)
    precision.set_defaults(handler=_precision)

    dead = commands.add_parser("dead-angles", help="Evaluate the V3.7 rank proxy for single-bit angle changes")
    dead.add_argument("--checkpoint", type=Path, required=True)
    dead.add_argument("--bits", type=int, default=11)
    dead.set_defaults(handler=_dead_angles)

    spectrum = commands.add_parser("spectrum", help="Compute the relaxed shifted-ERI PSD rank bound")
    spectrum.add_argument("--data-root", type=Path, required=True)
    spectrum.add_argument("--threshold", type=float, default=0.02, help="Residual tolerance in Hartree")
    spectrum.set_defaults(handler=_spectrum)
    dqi.add_arguments(commands)


def run(args: argparse.Namespace) -> dict:
    return args.handler(args)
