"""Probe general XOR semantics using a published circuit's recovered live words."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from angle import measure
from phase_audit import sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('family', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--seed', type=int, default=20261212)
    parser.add_argument('--shots', type=int, default=8)
    args = parser.parse_args()
    if args.report.exists() or args.shots < 1:
        parser.error('Use a fresh report and positive shot count')
    from verifier.circuits import load_circuits, recover_words_from_circuits

    path = args.family / 'submission.npz'
    with np.load(path, allow_pickle=False) as archive:
        ensembles, bases, orbitals = archive['U'].shape
        nominal = archive['angle_words'] if 'angle_words' in archive else None
    words, layout, _ = recover_words_from_circuits(
        load_circuits(args.family), num_vectors=orbitals + ensembles*bases, num_angles=orbitals-1,
        shots_per_address=args.shots, seed=args.seed,
    )
    rows = measure(args.family, layout.brot, layout.batch_size, args.shots, args.seed, words)
    reachable = measure(args.family, layout.brot, layout.batch_size, args.shots, args.seed, words,
                        reachable_only=True)
    report = dict(factor_file_sha256=sha256(path), seed=args.seed, bits=layout.brot,
                  batch=layout.batch_size, shots_per_address=args.shots,
                  archived_word_differences=int(np.count_nonzero(nominal != words)) if nominal is not None else None,
                  dirty_shots=sum(r['shots'] for r in rows), dirty_failures=sum(r['failures'] for r in rows),
                  reachable_shots=sum(r['shots'] for r in reachable),
                  reachable_failures=sum(r['failures'] for r in reachable), circuits=rows)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'circuits'}))
    return int(bool(report['reachable_failures']))


if __name__ == '__main__':
    raise SystemExit(main())
