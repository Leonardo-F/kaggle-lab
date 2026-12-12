"""Improve the normalization at fixed ANGLE words by a channel rotation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from algorithms.chemistry_research.factorization import optimize_gauge
from phase_audit import sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--seed', type=int, default=20261212)
    parser.add_argument('--sweeps', type=int, default=6)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists():
        parser.error('Use fresh output paths')
    with np.load(args.checkpoint, allow_pickle=False) as archive:
        data = {key: archive[key] for key in archive.files}
    result = optimize_gauge(data['W'], data['H2_I'], library=args.library,
                            sweeps=args.sweeps, seed=args.seed)
    data['W'], data['H2_I'] = result.weights, result.h2_identity
    with args.output.open('xb') as stream:
        np.savez_compressed(stream, **data)
    report = dict(input_sha256=sha256(args.checkpoint), checkpoint_sha256=sha256(args.output),
                  seed=args.seed, sweeps=args.sweeps, rotations_accepted=result.accepted,
                  lcu_weight_term=result.norm_history.tolist(), gram_max_abs_error=result.gram_max_abs_error)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
