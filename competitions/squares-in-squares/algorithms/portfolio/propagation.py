"""Reuse a bounded set of independently generated source layouts."""
from collections import defaultdict
from math import ceil, sqrt

from algorithms.constructive.diagonal_strip import _add_borders
from algorithms.geometry.layout import MIN_SIDE_GAIN, extent
from algorithms.portfolio.candidate import Candidate
from algorithms.portfolio.selection import family


def provenance(source, **parameters):
    return {
        'seed_family': family(source), 'seed_method': source.method,
        'seed_source_n': source.source_n, 'seed_parameters': source.parameters, **parameters,
    }


def add_borders(pool, grids):
    by_family = defaultdict(dict)
    for n in grids:
        for candidate in pool.ranked(n):
            if candidate.method != 'grid':
                by_family[family(candidate)].setdefault(n, candidate)
    for name, candidates in by_family.items():
        for n, result in _add_borders({**grids, **candidates}).items():
            if result.method == 'l-border':
                result.parameters['seed_family'] = name
                pool.add(n, result)


def add_deletions(pool, max_n, max_drop, crop):
    if not max_drop:
        return
    donors = {n: pool.ranked(n) for n in range(2, max_n + 1)}
    for n in range(2, max_n):
        if n == int(sqrt(n)) ** 2:
            continue
        for donor_n in range(n + 1, min(n + max_drop, max_n) + 1):
            for donor in donors[donor_n]:
                if donor.method == 'grid' or donor.side > ceil(sqrt(n)) + (0.32 if crop else MIN_SIDE_GAIN):
                    continue
                tiles = donor.tiles[:n]
                pool.add(n, Candidate(tiles, 'delete', donor_n, provenance(donor), extent(tiles)))
                if crop:
                    cropped = rotated_crop(donor, n, ceil(sqrt(n)))
                    if cropped is not None:
                        pool.add(n, cropped)


def rotated_crop(donor, n, limit):
    import numpy as np

    from algorithms.geometry.layout import Tile
    from algorithms.portfolio.windows import EXPORT_CLEARANCE, WINDOW_ANGLES, Windows, rotate, tighten_rotation

    poses = np.array([(t.x, t.y, t.angle) for t in donor.tiles])
    best = None
    for angle in WINDOW_ANGLES[:5]:
        crop = Windows(rotate(poses, angle)).crop(n, limit)
        if crop is None:
            continue
        fitted, _ = tighten_rotation(crop)
        fitted[:, :2] = (fitted[:, :2] - fitted[:, :2].mean(axis=0)) * EXPORT_CLEARANCE
        tiles = [Tile(*pose) for pose in fitted.tolist()]
        side = extent(tiles)
        if side < limit - MIN_SIDE_GAIN:
            limit = side
            best = Candidate(tiles, 'rotated-crop', len(donor.tiles),
                             provenance(donor, window_angle_rad=float(angle)), side)
    return best
