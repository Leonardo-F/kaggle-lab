"""Restart a pressure search from self-generated layouts using a fixed random seed."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from contact_polish import enclosing_box
from rotated_windows import Windows, layout_side
from packing_batch import load_batch, write_updates

from algorithms.continuous.pressure import pressure_objective, search as restart_search

LOSS = None
SEED_OFFSET = 0


def init(lib, offset=0):
    global LOSS, SEED_OFFSET
    LOSS = pressure_objective(Path(lib))
    SEED_OFFSET = offset


def starts_for(n, seeds):
    best, side = enclosing_box(seeds[n])
    variants = [best]
    for m in range(n + 1, min(n + 8, 1001)):
        seed, other_side = enclosing_box(seeds[m])
        if other_side > side + .32:
            continue
        crop = Windows(seed).crop(n, other_side + 1e-7)
        if crop is not None:
            variants.append(enclosing_box(crop)[0])
    return variants


def search(work):
    n, starts, attempts = work
    return restart_search(n, starts, attempts, 20261123 + n + SEED_OFFSET, LOSS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--lib', type=Path, required=True)
    parser.add_argument('--targets', type=int, nargs='+', required=True)
    parser.add_argument('--attempts', type=int, default=80)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--seed-offset', type=int, default=0, help='shift the restart seeds to run a new campaign')
    args = parser.parse_args()
    if args.output.exists() or args.attempts < 1 or any(not 2 <= n <= 999 for n in args.targets):
        parser.error('Use a new output, positive attempts and targets in 2..999')
    rows, seeds = load_batch(args.input)
    targets = [(n, starts_for(n, seeds), args.attempts) for n in args.targets]
    updates = {}
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init, initargs=(args.lib.resolve(), args.seed_offset)) as pool:
        for n, poses, side in pool.map(search, targets):
            if side < layout_side(seeds[n]) - 2e-6:
                updates[n] = poses
                print(f'{n} {layout_side(seeds[n]):.9f} -> {side:.9f}', flush=True)
    write_updates(args.output, rows, seeds, updates)


if __name__ == '__main__':
    main()
