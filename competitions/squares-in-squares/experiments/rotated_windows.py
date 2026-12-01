"""Reuse larger certified packings by cropping and rotating their layouts."""

import argparse
import csv
import math
from pathlib import Path

import numpy as np

from contact_polish import Candidate, COLUMNS, Tile, _add_borders, enclosing_box, vertices
from clipped_rows import ClippedRows
from core_search import read_witnesses
from tilt_search import StripWitness, make_layout

from algorithms.portfolio.windows import (
    EXPORT_CLEARANCE, MIN_GAIN, WINDOW_ANGLES, Windows, layout_side, rotate, tighten_rotation,
)


def constructive_seeds():
    root = Path(__file__).resolve().parent / 'witnesses'
    for _, core in read_witnesses(root / 'core_witnesses.tsv'):
        yield core.layout()
    for line in (root / 'clipped_witnesses.tsv').read_text().splitlines():
        size, side, phase, *corners = line.split()
        yield ClippedRows(int(size), float(side), float(phase), *map(int, corners)).layout()
    for line in (root / 'tilt_witnesses.tsv').read_text().splitlines():
        k, side, _, theta, phase, first, last = line.split()
        witness = StripWitness(int(k), float(theta), float(phase), int(first), int(last))
        yield make_layout(witness, float(side) + 1e-9)


def improve(groups, max_drop, scan_witnesses):
    base = {n: np.array(tiles) for n, tiles in groups.items()}
    best = base.copy()
    lengths = {n: layout_side(tiles) for n, tiles in base.items()}
    origins = {}

    def consider(n, poses, source, method):
        poses, side = tighten_rotation(poses)
        if side > lengths[n] - MIN_GAIN:
            return
        poses[:, :2] *= EXPORT_CLEARANCE
        side = layout_side(poses)
        if side < lengths[n] - MIN_GAIN:
            best[n], lengths[n], origins[n] = poses, side, (source, method)

    def scan(poses, is_base):
        size = len(poses)
        if size in lengths and lengths[size] > math.sqrt(size) + MIN_GAIN:
            consider(size, poses, size, 'rigid rotation')
        angles = WINDOW_ANGLES if is_base else WINDOW_ANGLES[:5]
        for angle in angles:
            window = Windows(rotate(poses, angle))
            for n in range(min(size - 1, 1000), max(1, size - max_drop) - 1, -1):
                # Allow a sub-degree change in angle after the crop.
                limit = lengths[n] - MIN_GAIN + (.012 if angle == 0 else 0.)
                if lengths[n] - math.sqrt(n) <= MIN_GAIN:
                    continue
                crop = window.crop(n, limit)
                if crop is not None:
                    consider(n, crop, size, 'rotated crop')

    for poses in base.values():
        scan(poses, True)
    if scan_witnesses:
        for layout in constructive_seeds():
            poses = np.array([(tile.x, tile.y, tile.angle) for tile in layout])
            scan(poses, False)

    candidates = {n: Candidate([Tile(*v) for v in poses], 'window', n, {}, lengths[n])
                  for n, poses in best.items()}
    extended = _add_borders(candidates)
    for n, candidate in extended.items():
        if candidate.side < lengths[n] - MIN_GAIN:
            lengths[n] = candidate.side
            best[n] = np.array([(tile.x, tile.y, tile.angle) for tile in candidate.tiles])
            origins[n] = (candidate.source_n, 'L border')
    for n, (source, method) in sorted(origins.items()):
        print(f'{n:4d}  {source:4d}  {method:15s}  {layout_side(base[n]):.9f} -> {lengths[n]:.9f}')
    return {n: best[n] for n in origins}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--max-drop', type=int, default=18)
    parser.add_argument('--witnesses', action='store_true', help='Scan alternate constructive layouts')
    args = parser.parse_args()
    if args.output.exists() or args.max_drop < 1:
        parser.error('Use a fresh output path and a positive crop budget')

    with args.input.open(newline='', encoding='utf-8') as stream:
        reader = csv.reader(stream)
        if tuple(next(reader)) != COLUMNS:
            parser.error('Expected a standard packing CSV')
        groups = {n: [] for n in range(1, 1001)}
        for _, count, _, x, y, angle in reader:
            groups[int(count)].append((float(x), float(y), float(angle)))
    if any(len(tiles) != n for n, tiles in groups.items()):
        parser.error('Expected all 1,000 puzzles')
    changed = improve(groups, args.max_drop, args.witnesses)
    with args.input.open(newline='', encoding='utf-8') as source, args.output.open(
            'x', newline='', encoding='utf-8') as output:
        reader, writer = csv.reader(source), csv.writer(output)
        writer.writerow(next(reader))
        for row in reader:
            n = int(row[1])
            if n in changed:
                row[3:] = [repr(float(v)) for v in changed[n][int(row[2])]]
            writer.writerow(row)


if __name__ == '__main__':
    main()
