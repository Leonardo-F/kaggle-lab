"""Polish selected packings by linearizing contacts, then try deletion and L borders."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'algorithms'))
from constructions import Candidate
from packing import COLUMNS, Tile, extent
from strip_search import MIN_SIDE_GAIN, _add_borders

from algorithms.geometry.array import enclosing_box, nearby_contacts, perpendicular, vertices
from algorithms.continuous.contact import (
    EXPORT_DILATION, SIDE_GAIN, WIDE_RADII, linear_step, quench, separate,
)


def polish(work):
    n, baseline, restarts, wide = work
    poses = np.array([(tile.x, tile.y, tile.angle) for tile in baseline.tiles])
    if wide:
        best, side = poses, baseline.side
        rng = np.random.default_rng(n+20261123)
        aligned = abs(np.sin(poses[:, 2]*2)) < .05
        for sigma in (0, .001, .003, .006):
            seed = poses.copy()
            if sigma:
                perturbation = rng.normal(0, sigma, poses.shape)
                perturbation[aligned] *= .3
                seed += perturbation
            seed, _ = separate(seed)
            candidate, length = quench(seed, .22, radii=WIDE_RADII, steps=6)
            if length < side:
                best, side = candidate, length
    else:
        best, side = quench(poses)
        if restarts:
            initial, _ = enclosing_box(poses)
            rng = np.random.default_rng(n)
            for sigma in (.0001, .001, .003):
                candidate, _ = separate(initial+rng.normal(0, sigma, initial.shape))
                candidate, length = quench(candidate, time_limit=1.2)
                if length < side:
                    best, side = candidate, length
    best[:, :2] = (best[:, :2]-best[:, :2].mean(axis=0))*EXPORT_DILATION
    tiles = [Tile(*coordinates) for coordinates in best.tolist()]
    side = extent(tiles)
    return n, Candidate(tiles, 'contact-lp', n, {}, side)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--targets', type=int, nargs='+', default=[])
    parser.add_argument('--restart', type=int, nargs='*', default=[])
    parser.add_argument('--wide', type=int, nargs='*', default=[], help='Allow greater changes to contacts and orientations')
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('Use a separate output CSV')
    with args.input.open(newline='', encoding='utf-8') as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            parser.error('Expected a packing CSV')
        groups = {}
        for row in reader:
            groups.setdefault(int(row['n']), []).append(row)
    if set(groups) != set(range(1, 1001)) or any(len(rows) != n for n, rows in groups.items()):
        parser.error('Expected all 1,000 packings with exactly n squares each')
    targets = sorted(set(args.targets)|set(args.restart)|set(args.wide))
    if not targets:
        parser.error('Select at least one puzzle with --targets, --restart or --wide')
    if any(n not in groups for n in targets):
        parser.error('All targets must be in 1..1000')
    base = {}
    for n, rows in groups.items():
        tiles = [Tile(*(float(row[key]) for key in COLUMNS[3:])) for row in rows]
        base[n] = Candidate(tiles, 'baseline', n, {}, extent(tiles))
    best = base.copy()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for n, candidate in pool.map(polish, ((n, base[n], n in args.restart, n in args.wide) for n in targets)):
            if candidate.side < base[n].side-SIDE_GAIN:
                best[n] = candidate

    for n in range(999, 0, -1):
        next_packing = best[n+1]
        if next_packing.side < best[n].side-MIN_SIDE_GAIN:
            tiles = next_packing.tiles[:n]
            best[n] = Candidate(tiles, 'deletion', next_packing.source_n, {}, extent(tiles))
    best = _add_borders(best)

    with args.output.open('x', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for n, candidate in sorted(best.items()):
            rows = groups[n]
            if candidate.side < base[n].side-MIN_SIDE_GAIN:
                for row, tile in zip(rows, candidate.tiles):
                    row.update(x=repr(tile.x), y=repr(tile.y), angle=repr(tile.angle))
            writer.writerows(rows)


if __name__ == '__main__':
    main()
