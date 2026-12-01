"""Retain several construction structures before choosing a feasible winner."""
from collections import defaultdict
from math import pi

from algorithms.geometry.layout import MIN_SIDE_GAIN, validate_layout


def family(candidate):
    method = candidate.method.split('/', 1)[0]
    if method in ('l-border', 'delete', 'rotated-crop', 'contact', 'pressure'):
        return candidate.parameters['seed_family']
    return method


def orientation_profile(tiles):
    """Summarize the relative abundance of 15-degree orientation intervals."""
    bins = [0] * 6
    for tile in tiles:
        sector = round(tile.angle / (pi / 12)) % len(bins)
        bins[sector] += 1
    return tuple(round(8 * count / len(tiles)) for count in bins)


class CandidatePool:
    def __init__(self, limit: int):
        self.limit = limit
        self._groups = defaultdict(dict)

    def add(self, n, candidate):
        if len(candidate.tiles) != n:
            raise ValueError(f'n={n}: candidate has {len(candidate.tiles)} tiles')
        group = self._groups[n]
        key = (family(candidate), candidate.method.split('/', 1)[0], orientation_profile(candidate.tiles))
        current = group.get(key)
        if current is None or candidate.side < current.side - MIN_SIDE_GAIN:
            group[key] = candidate

    def ranked(self, n):
        group = self._groups[n]
        ordered = sorted(group, key=lambda key: (group[key].side, group[key].method))
        candidates = [group[key] for key in ordered]
        signatures = {id(group[key]): key[2] for key in ordered}
        by_family = {}
        for candidate in candidates:
            by_family.setdefault(family(candidate), candidate)
        diverse = list(by_family.values())
        if len(diverse) >= self.limit:
            return diverse[:self.limit]
        selected = {id(c) for c in diverse}
        profiles = {signatures[id(c)] for c in diverse}
        secondary, similar = [], []
        layouts = {tuple(c.tiles) for c in diverse}
        for candidate in candidates:
            if id(candidate) in selected or tuple(candidate.tiles) in layouts:
                continue
            profile = signatures[id(candidate)]
            (similar if profile in profiles else secondary).append(candidate)
            profiles.add(profile)
            layouts.add(tuple(candidate.tiles))
        return (diverse + secondary + similar)[:self.limit]

    def feasible(self, n):
        candidates = [c for c in self.ranked(n) if c.method == 'grid' or not validate_layout(c.tiles)]
        if not candidates:
            grid = next(c for c in self._groups[n].values() if c.method == 'grid')
            candidates = [grid]
        return sorted(candidates, key=lambda c: (c.side, c.method))
