"""Run the Python, C++ and Node constructors without archived recipes."""
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import shutil
import subprocess

from algorithms.constructive.clipped_rows import add_clipped_rows
from algorithms.constructive.diagonal_strip import search_portfolio
from algorithms.constructive.grid import grid_layout
from algorithms.constructive.rotated_core import add_cores, read_witnesses
from algorithms.constructive.templates import build_portfolio
from algorithms.constructive.tilted_band import add_rectangular_cores, improve
from algorithms.geometry.layout import MIN_SIDE_GAIN, Tile, extent
from algorithms.native.build import SCANNERS, build
from algorithms.portfolio.candidate import Candidate
from algorithms.portfolio.propagation import add_borders, add_deletions
from algorithms.portfolio.selection import CandidatePool

BAND_SEARCH = Path(__file__).with_name('double_band_search.cjs')


def band_trials(k, count, seed):
    """Allocate trials from container size and a seed shared across ablations."""
    rng = random.Random(f'{seed}:{k}:bands')
    for index in range(count):
        # Rotate the fraction strata by a seeded offset. Use both shallow
        # and deep strips and exercise the overlapping seam on alternating trials.
        fraction = (index % 8 + rng.uniform(.25, .95)) / 8
        a = rng.randrange(1, k)
        b = rng.randrange(1, k)
        angles = [45, 60, 75, rng.uniform(30, 85)]
        yield {'fraction': fraction, 'a': a, 'b': b,
               'overlap': rng.uniform(.25, .75) * b if index % 2 else 0,
               'angles': angles}


def native_rows(name, max_k, directory, checkpoint):
    missing = [k for k in range(2, max_k + 1) if checkpoint.get_scan(name, k) is None]
    if missing:
        tool = build(SCANNERS[name], directory)
        for k in missing:
            rows = subprocess.check_output([str(tool), str(k), str(k)], text=True)
            checkpoint.put_scan(name, k, rows)
    path = directory / (name + '.tsv')
    path.write_text(''.join(checkpoint.get_scan(name, k) for k in range(2, max_k + 1)), encoding='utf-8')
    return path


def add_native(name, path, grids, pool):
    if name == 'tilted-band':
        portfolios = [improve(grids, path)]
    elif name == 'rotated-core':
        groups = defaultdict(list)
        for n, core in read_witnesses(path):
            if n <= max(grids):
                groups[core.p == core.q].append((n, core))
        portfolios = [add_cores(grids, rows, rectangles=not square, borders=False)
                      for square, rows in groups.items()]
    else:
        portfolios = [add_clipped_rows(grids, path)]
    for portfolio in portfolios:
        add_non_grid(portfolio, pool)


def add_non_grid(portfolio, pool):
    for n, candidate in portfolio.items():
        if candidate.method != 'grid':
            pool.add(n, candidate)


def add_double_bands(grids, pool, max_k, budget, seed, checkpoint):
    node = shutil.which('node')
    if node is None:
        raise RuntimeError('Node.js is required for double-band construction')
    for k in range(2, max_k + 1):
        saved = checkpoint.get_scan('double-band', k)
        if saved is None:
            request = json.dumps({'k': k, 'trials': list(band_trials(k, budget.band_trials, seed))})
            saved = subprocess.check_output([node, str(BAND_SEARCH)], input=request, text=True)
            checkpoint.put_scan('double-band', k, saved)
        for match in json.loads(saved):
            full = [Tile(*pose) for pose in match['tiles']]
            for n in range(k*k + 1, min(max(grids), len(full)) + 1):
                tiles = full[:n]
                side = extent(tiles)
                if side < grids[n].side - MIN_SIDE_GAIN:
                    pool.add(n, Candidate(tiles, match['method'], len(full), {'recipe': match['recipe']}, side))


def generate(max_n, seed, budget, directory, checkpoint):
    grids = {}
    for n in range(1, max_n + 1):
        tiles = grid_layout(n)
        grids[n] = Candidate(tiles, 'grid', n, {}, extent(tiles))
    pool = CandidatePool(budget.pool_size)
    for n, candidate in grids.items():
        pool.add(n, candidate)
    max_k = min(31, math.isqrt(max_n - 1))
    for name in budget.families:
        if name == 'templates':
            for method in ('four-corners', 'diamond-staircase'):
                add_non_grid(build_portfolio(max_n, methods=(method,)), pool)
        elif name == 'diagonal-strip':
            add_non_grid(search_portfolio(grids, method='diagonal'), pool)
        elif name == 'off-centre-core':
            add_non_grid(add_rectangular_cores(grids), pool)
        elif name in SCANNERS:
            add_native(name, native_rows(name, max_k, directory, checkpoint), grids, pool)
        elif name == 'double-band' and budget.band_trials and max_k >= 2:
            add_double_bands(grids, pool, max_k, budget, seed, checkpoint)
    if budget.borders:
        add_borders(pool, grids)
    add_deletions(pool, max_n, budget.max_drop, budget.crop)
    return pool
