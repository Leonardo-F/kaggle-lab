"""Run the existing optimizers with a common acceptance and reporting contract."""
from time import perf_counter

from algorithms.geometry.layout import MIN_SIDE_GAIN, Tile, extent, layout_score, validate_layout
from algorithms.portfolio.candidate import Candidate
from algorithms.portfolio.propagation import provenance
from algorithms.portfolio.selection import family


def make_optimizers(budget, directory):
    if not budget.optimizers:
        return {}

    from algorithms.continuous.contact import optimize

    optimizers = {'contact': (budget.lp_steps,
                             lambda n, poses, seed: optimize((n, poses, budget.lp_steps)))}
    if 'pressure' in budget.optimizers:
        from algorithms.continuous.pressure import pressure_objective, search
        from algorithms.native.build import build

        loss = pressure_objective(build('pressure_loss', directory))
        optimizers['pressure'] = (budget.pressure_attempts,
                                  lambda n, poses, seed: search(n, [poses], budget.pressure_attempts, seed, loss))
    return {name: optimizers[name] for name in budget.optimizers}


def refine_candidates(n, candidates, limit, optimizers, seed):
    if not optimizers:
        return candidates, []

    import numpy as np

    output, attempts = list(candidates), []
    seeds_by_family = {}
    for candidate in candidates:
        seeds_by_family.setdefault(family(candidate), candidate)
    seeds = list(seeds_by_family.values())
    used = {id(c) for c in seeds}
    seeds.extend(c for c in candidates if id(c) not in used)
    for seed_index, candidate in enumerate(seeds[:limit]):
        poses = np.array([(tile.x, tile.y, tile.angle) for tile in candidate.tiles])
        for name, (work_limit, runner) in optimizers.items():
            run_seed = (seed + 1009 * n + seed_index) % (2**64)
            start = perf_counter()
            _, fitted, _ = runner(n, poses.copy(), run_seed)
            status, side = 'illegal', None
            if np.isfinite(fitted).all():
                fitted[:, :2] -= fitted[:, :2].mean(axis=0)
                tiles = [Tile(*row) for row in fitted.tolist()]
                fitted_side = extent(tiles)
                if np.isfinite(fitted_side):
                    side, status = fitted_side, 'no-gain'
                if side is not None and side < candidate.side - MIN_SIDE_GAIN:
                    try:
                        status = 'illegal' if validate_layout(tiles) else 'improved'
                    except ValueError:
                        status = 'illegal'
            if status == 'improved':
                output.append(Candidate(tiles, name, n,
                                        provenance(candidate, seed=run_seed, work_limit=work_limit), side))
            attempts.append({
                'method': name, 'from': candidate.method, 'seed': run_seed, 'work_limit': work_limit,
                'status': status, 'side_before': candidate.side, 'side_after': side,
                'score_before': layout_score(n, candidate.side),
                'score_after': layout_score(n, side) if side is not None else None,
                'seconds': perf_counter() - start,
            })
    return sorted(output, key=lambda c: c.side), attempts
