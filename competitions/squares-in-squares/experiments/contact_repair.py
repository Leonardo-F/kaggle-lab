"""Compress self-generated packings with alternating angle steps and exact face constraints."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from math import sqrt
from pathlib import Path

import numpy as np

from contact_polish import Candidate, COLUMNS, Tile, enclosing_box, extent, linear_step, nearby_contacts
from packing_batch import MIN_GAIN, _add_borders, load_batch

from algorithms.continuous.contact import optimize, repair


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--min-n', type=int, default=1)
    parser.add_argument('--max-n', type=int, default=1000)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--steps', type=int, default=4)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.min_n <= args.max_n <= 1000 or args.steps < 1:
        parser.error('Use a new output, positive steps and a valid puzzle range')

    rows, seeds = load_batch(args.input)
    sides = {n: enclosing_box(seed)[1] for n, seed in seeds.items()}
    targets = [(n, seed, args.steps) for n, seed in seeds.items()
               if args.min_n <= n <= args.max_n and np.any(abs(np.sin(2 * seed[:, 2])) > 1e-5)]
    best = {n: Candidate([Tile(*pose) for pose in seed], 'baseline', n, {}, sides[n])
            for n, seed in seeds.items()}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for n, poses, side in pool.map(optimize, targets, chunksize=1):
            if side < sides[n] - MIN_GAIN:
                # Recenter before exporting to retain precision in decimal coordinates.
                poses[:, :2] -= poses[:, :2].mean(axis=0)
                tiles = [Tile(*pose) for pose in poses.tolist()]
                best[n] = Candidate(tiles, 'contact-repair', n, {}, extent(tiles))
                print(f'{n} {sides[n]:.9f} -> {side:.9f}', flush=True)

    best = _add_borders(best)
    with args.output.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        improved = 0
        gain = 0.
        for n, candidate in sorted(best.items()):
            if candidate.side < sides[n] - MIN_GAIN:
                improved += 1
                gain += (sides[n] - candidate.side) / sqrt(n)
                for row, tile in zip(rows[n], candidate.tiles):
                    row[3:] = [repr(tile.x), repr(tile.y), repr(tile.angle)]
            writer.writerows(rows[n])
    print(json.dumps({'improved': improved, 'gain': gain}), flush=True)


if __name__ == '__main__':
    main()
