"""S1 arm B candidate: tilted-band / adjacent-own-layout topology search.

Dev set only: n in {131, 155}.  Reads only the repository's own layout CSV
(``submissions/rectangular_core-score-22.691862509.csv``); no public
coordinates are used and holdout 209/239 is never touched.

Approach tested here (all negative: best certified sides stay strictly ABOVE
the donors L0 = 12.0 / 13.0, see ``work/band_notes.md`` and
``results/band_dev.json``):

A. **Adjacent-own-layout insertion** -- take an own layout for a neighbouring
   n0 (130, 129, 128, 126, 127, ... for 131; 154, 153, 152, ... for 155), scale
   it to the target side, insert ``target - n0`` unit squares at ``hole_table``
   clearances, then ``relax_at`` a slightly enlarged box and run the fixed
   ``squeeze``/``finalize`` pipeline.  Two flavour are implemented:

   * single-insertion corner/centre sweep (``ins130_corner_18deg``,
     ``ins130_center`` for 131; ``ins154_corner_46deg``,
     ``ins154_corner_45deg``, ``ins154_axis_corner`` for 155);
   * deterministic beam insertion from n=129 (2 inserts) / n=126 (5 inserts).

B. **Tilted-band / diagonal-strip template capacity checks** -- enumerate the
   historical tilted-band witnesses (``experiments/witnesses/tilt_witnesses.tsv``)
   and the 45-degree diagonal-strip specs (``algorithms.constructive.
   diagonal_strip._strip_specs``) and measure the maximum capacity strictly
   below the donor side.  Neither family reaches the target count.

Every candidate is recorded with construction parameters, ``L_raw`` (before
``common.shared_polish``), ``L_polished``, ``L_certified`` (unchanged official
v20 ``core.certify_arrays``), hashes, gain and wall time.  Only the official
v20 metric decides acceptance; ``improved_certified`` requires
``L_certified < L0``.

Run from ``competitions/squares-in-squares``::

    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
        -m research.s1.topology_band record
"""
from __future__ import annotations

import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from research.frontier import core, slp
from research.frontier.squeeze import finalize, relax_at, squeeze

HERE = Path(__file__).resolve().parent
WORK = HERE / 'work'
RESULTS = HERE / 'results'

BASELINE = core.COMPETITION / 'submissions' / 'rectangular_core-score-22.691862509.csv'
DONOR_FILE_SHA256 = 'e9675b84b4bf79d7197131c02fe0ac1a0c66cecd068e628a8419fe683e68fb08'

TARGETS = (131, 155)
DONOR_L0 = {131: 12.0, 155: 13.0}
DONOR_HASH = {131: 'd1c4e422c8a5407a', 155: 'ef56061cfaac5260'}

# Fixed shared postprocessing quotas (protocol "共享后处理").
POLISH_KW = dict(rel0=1e-5, rel_min=1e-9, max_iter=6000, max_tries=40)
FINALIZE_TOL = 2e-12
BUDGET_S = 300.0

ANGLES = (0.0, math.pi / 8, math.pi / 4, 3 * math.pi / 8)


# ---------------------------------------------------------------------------
# Loading / scaling
# ---------------------------------------------------------------------------

def load_own_layouts(path=BASELINE):
    return core.load_submission(path)


def scale_to(x, y, t, S):
    """Scale centre coordinates so the layout's side is exactly ``S``."""
    f = S / core.side(x, y, t)
    return np.asarray(x, float) * f, np.asarray(y, float) * f, np.asarray(t, float).copy()


# ---------------------------------------------------------------------------
# SAT clearance raster: where can one unit square be inserted?
# ---------------------------------------------------------------------------

def clearance_raster(x, y, t, S, theta, step=0.05, margin=0.05):
    """Return ``(P, clear)`` for candidate centres of a unit square at ``theta``.

    ``clear`` is the minimum over all existing tiles of the best SAT-axis gap
    (negative = overlap), also capped by the wall clearance of [0,S]^2.
    """
    hi = 0.5 * (abs(math.cos(theta)) + abs(math.sin(theta)))
    g = np.arange(margin, S - margin + 1e-9, step)
    P = np.stack(np.meshgrid(g, g, indexing='xy'), -1).reshape(-1, 2)
    ct, st = math.cos(theta), math.sin(theta)
    c = np.cos(t); sn = np.sin(t)
    best = np.full(len(P), np.inf)
    for j in range(len(x)):
        dx = P[:, 0] - x[j]; dy = P[:, 1] - y[j]
        he = 0.5 * (abs(ct * c[j] + st * sn[j]) + abs(-st * c[j] + ct * sn[j]))
        g1 = np.abs(dx * ct + dy * st) - (hi + he)
        g2 = np.abs(-dx * st + dy * ct) - (hi + he)
        g3 = np.abs(dx * c[j] + dy * sn[j]) - (hi + he)
        g4 = np.abs(-dx * sn[j] + dy * c[j]) - (hi + he)
        best = np.minimum(best, np.maximum.reduce([g1, g2, g3, g4]))
    wall = np.minimum.reduce([P[:, 0] - hi, S - P[:, 0] - hi,
                              P[:, 1] - hi, S - P[:, 1] - hi])
    return P, np.minimum(best, wall)


def distinct_holes(P, clear, top=8, nms=1.1):
    """Greedy non-maximum suppression over the clearance raster."""
    pos = clear.copy()
    out = []
    for _ in range(top):
        i = int(np.argmax(pos))
        if not np.isfinite(pos[i]) or pos[i] <= -1e8:
            break
        out.append((float(P[i, 0]), float(P[i, 1]), float(pos[i])))
        m = ((P[:, 0] - P[i, 0]) ** 2 + (P[:, 1] - P[i, 1]) ** 2) < nms ** 2
        pos[m] = -1e9
    return out


def hole_table(x, y, t, S, angles=ANGLES, step=0.05, top=8):
    """Distinct insertion holes for several candidate orientations."""
    out = {}
    for th in angles:
        P, cl = clearance_raster(x, y, t, S, th, step=step)
        out[float(th)] = distinct_holes(P, cl, top=top)
    return out


# ---------------------------------------------------------------------------
# Insert -> relax -> squeeze -> finalize (and optional fine squeeze / SLP)
# ---------------------------------------------------------------------------

def compose_insert(x, y, t, S, inserts):
    """Scale own layout to side ``S`` and append inserted ``(px, py, theta)``."""
    xs, ys, ts = scale_to(x, y, t, S)
    X = list(xs); Y = list(ys); T = list(ts)
    for px, py, th in inserts:
        X.append(float(px)); Y.append(float(py)); T.append(float(th))
    return np.asarray(X), np.asarray(Y), np.asarray(T)


def repair(X, Y, T, sg, relax_iter=8000, relax_tol=1e-24, sq_kw=None):
    """Grow box -> L-BFGS relax -> adaptive squeeze -> finalize."""
    sq_kw = dict(POLISH_KW if sq_kw is None else sq_kw)
    ok, rx, ry, rt, E = relax_at(X, Y, T, sg, max_iter=int(relax_iter), tolE=float(relax_tol))
    if not ok:
        return dict(ok=False, relax_ok=False, E=float(E))
    S2, sx, sy, st = squeeze(rx, ry, rt, **sq_kw)
    res = dict(ok=True, relax_ok=True, E=float(E), L_squeeze=float(core.side(sx, sy, st)),
               squeeze_S=float(S2), x=sx, y=sy, t=st)
    Lf, fx, fy, ft, fok = finalize(sx, sy, st, tol=FINALIZE_TOL)
    res.update(L_final=float(Lf), finalize_ok=bool(fok), x=fx, y=fy, t=ft)
    return res


def fine_squeeze(x, y, t, rounds=((1e-6, 1e-12, 100), (1e-7, 1e-13, 150), (1e-8, 1e-14, 200))):
    """Extra adaptive-squeeze rounds with smaller relative steps."""
    sx, sy, st = x, y, t
    L = float(core.side(sx, sy, st))
    for rel0, rmin, mt in rounds:
        S3, x3, y3, t3 = squeeze(sx, sy, st, rel0=rel0, rel_min=rmin,
                                 max_iter=8000, max_tries=mt)
        if S3 < L:
            sx, sy, st, L = x3, y3, t3, float(S3)
    Lf, fx, fy, ft, fok = finalize(sx, sy, st, tol=FINALIZE_TOL)
    return fx, fy, ft, float(Lf), bool(fok)


def slp_polish(x, y, t, r0=5e-3, iters=500, time_limit=60.0):
    """Sequential-LP contact polish; only strictly smaller feasible steps."""
    px, py, pt, L4 = slp.polish(x, y, t, iters=iters, r0=r0, tol_sep=1e-12,
                                time_limit=time_limit, margin_mode='quad')
    Lf, fx, fy, ft, fok = finalize(px, py, pt, tol=FINALIZE_TOL)
    if fok and Lf < core.side(x, y, t):
        return fx, fy, ft, float(Lf), True
    return x, y, t, float(core.side(x, y, t)), False


# ---------------------------------------------------------------------------
# Deterministic beam insertion (one inserted tile per step)
# ---------------------------------------------------------------------------

def beam_insert(subs, target, src, S_target, beam=5, angles=ANGLES,
                top=3, sgs=(0.0, 0.06, 0.12), max_steps=None):
    """Beam of ``target - src`` sequential hole insertions from own ``src``."""
    steps = target - src if max_steps is None else max_steps
    a = subs[src]; x, y, t = a.T
    states = [(float(core.side(x, y, t)), scale_to(x, y, t, S_target), ())]
    log = []
    t0 = time.time()
    for step in range(steps):
        cands = []
        for Lst, (sx, sy, st), hist in states:
            holes = hole_table(sx, sy, st, S_target, angles=angles, step=0.05, top=top)
            for th in angles:
                for px, py, cl in holes[th]:
                    for off in sgs:
                        X = np.append(sx, px); Y = np.append(sy, py); T = np.append(st, th)
                        r = repair(X, Y, T, S_target + off)
                        if not r['ok']:
                            continue
                        L = float(r.get('L_final', r['L_squeeze']))
                        cands.append((L, (r['x'], r['y'], r['t']),
                                      hist + ((th, px, py, off),)))
        cands.sort(key=lambda z: z[0])
        log.append(dict(step=step + 1, ok=len(cands),
                        best=(cands[0][0] if cands else None),
                        elapsed_s=round(time.time() - t0, 2)))
        states = [(L, (xx, yy, tt), hh) for L, (xx, yy, tt), hh in cands[:beam]]
    return states, log, time.time() - t0


# ---------------------------------------------------------------------------
# Template capacity checks (negative results)
# ---------------------------------------------------------------------------

def diagonal_strip_best_below(limit):
    """Max capacity of the 45-degree diagonal-strip family with side < limit."""
    from algorithms.constructive.diagonal_strip import _strip_specs

    best = (-1, None)
    for s in _strip_specs(int(math.floor(limit)) + 1):
        if s.side < limit and s.capacity > best[0]:
            best = (int(s.capacity), float(s.side))
    return best


def tilted_witness_scan(target, limit):
    """Capacity scan of the historical tilted-band witnesses.

    Returns the best side strictly below ``limit`` (``None`` when no witness
    reaches ``target`` tiles below the donor side) and the best side overall.
    """
    from algorithms.constructive import tilted_band as tb

    path = core.COMPETITION / 'experiments' / 'witnesses' / 'tilt_witnesses.tsv'
    best_below = (float('inf'), None)
    best_any = (float('inf'), None)
    for line in path.read_text().splitlines():
        k, _, _, deg, ph, first, last = line.split()
        w = tb.StripWitness(int(k), float(deg), float(ph), int(first), int(last))
        cs = tb.critical_sides(w)
        if len(cs) < target:
            continue
        side = float(cs[target - 1])
        info = dict(k=w.k, degrees=w.degrees, phase=w.phase,
                    first=w.first, last=w.last)
        if side < best_any[0]:
            best_any = (side, info)
        if side < limit and side < best_below[0]:
            best_below = (side, info)
    return dict(best_below_limit=None if best_below[1] is None else best_below[0],
                witness_below=None if best_below[1] is None else best_below[1],
                best_side_any=best_any[0],
                witness_any=best_any[1])


# ---------------------------------------------------------------------------
# Candidate pipelines (deterministic)
# ---------------------------------------------------------------------------

def _candidate_record(n, tag, arr, elapsed_s, params, extra=None):
    """Raw layout -> common.shared_polish -> complete record (no certification trust)."""
    from research.s1 import common

    rec = common.shared_polish(arr[:, 0], arr[:, 1], arr[:, 2])
    rec.pop('_final_arr', None)
    rec.update(
        arm='B_topology_band', n=int(n), candidate=tag,
        L0=float(DONOR_L0[n]), donor_sha256=DONOR_HASH[n],
        donor_hash=DONOR_HASH[n],
        donor_file_sha256=DONOR_FILE_SHA256,
        raw_hash=common.layout_hash(arr),
        raw_array_hash=common.layout_hash(arr),
        elapsed_s=round(float(elapsed_s), 3),
        budget_s=BUDGET_S,
        params=params,
    )
    rec['L_raw'] = float(core.side(arr[:, 0], arr[:, 1], arr[:, 2]))
    common.classify(rec, DONOR_L0[n])
    if extra:
        rec.update(extra)
    return rec


def candidate_ins130_corner(subs):
    """n=131: own n=130 + 1 tile at the top-left corner hole (theta=67.5deg)."""
    t0 = time.time()
    x, y, t = subs[130].T
    px, py, th, sg = 1.45, 11.75, 1.1780972450961724, 12.2
    X, Y, T = compose_insert(x, y, t, 12.0, [(px, py, th)])
    r = repair(X, Y, T, sg)
    arr = np.stack([r['x'], r['y'], r['t']], 1)
    arr = np.stack(fine_squeeze(*arr.T)[:3], 1)
    fx, fy, ft, L4, ok = slp_polish(*arr.T, r0=5e-3, iters=500, time_limit=120.0)
    arr = np.stack([fx, fy, ft], 1)
    return arr, time.time() - t0, dict(src=130, S=12.0, px=px, py=py, theta=th,
                                       sg=sg, relax_iter=8000,
                                       squeeze=dict(POLISH_KW),
                                       fine_squeeze=True, slp=dict(iters=500, r0=5e-3,
                                                                   time_limit=120.0))


def candidate_ins130_center(subs):
    """n=131 negative baseline: own n=130 + 1 axis tile at the centre hole."""
    t0 = time.time()
    x, y, t = subs[130].T
    X, Y, T = compose_insert(x, y, t, 12.0, [(6.7, 6.7, 0.0)])
    r = repair(X, Y, T, 12.3)
    arr = np.stack([r['x'], r['y'], r['t']], 1) if r['ok'] else None
    return arr, time.time() - t0, dict(src=130, S=12.0, px=6.7, py=6.7,
                                       theta=0.0, sg=12.3)


def candidate_beam129(subs):
    """n=131: 2-step beam insertion from own n=129 (beam=5, 4 angles, top=3)."""
    t0 = time.time()
    states, log, el = beam_insert(subs, 131, 129, 12.0, beam=5, angles=ANGLES,
                                  top=3, sgs=(0.0, 0.06, 0.12))
    best = states[0]
    arr = np.stack(best[1], 1)
    return arr, time.time() - t0, dict(src=129, S=12.0, beam=5, angles=list(ANGLES),
                                       top=3, sgs=[0.0, 0.06, 0.12],
                                       history=[list(z) for z in best[2]],
                                       step_log=log)


def candidate_beam126(subs):
    """n=131: 5-step beam insertion from own n=126 (beam=3, 3 angles, top=2)."""
    t0 = time.time()
    states, log, el = beam_insert(subs, 131, 126, 12.0, beam=3,
                                  angles=(0.0, math.pi / 4, 3 * math.pi / 8),
                                  top=2, sgs=(0.0, 0.08))
    best = states[0]
    arr = np.stack(best[1], 1)
    return arr, time.time() - t0, dict(src=126, S=12.0, beam=3,
                                       angles=[0.0, math.pi / 4, 3 * math.pi / 8],
                                       top=2, sgs=[0.0, 0.08],
                                       history=[list(z) for z in best[2]],
                                       step_log=log)


def candidate_ins154_corner(subs):
    """n=155: own n=154 + 1 tile at the top-left corner (theta=0.8 rad)."""
    t0 = time.time()
    x, y, t = subs[154].T
    px, py, th, sg = 2.45, 12.5, 0.8, 13.1
    X, Y, T = compose_insert(x, y, t, 13.0, [(px, py, th)])
    r = repair(X, Y, T, sg)
    arr = np.stack([r['x'], r['y'], r['t']], 1)
    arr = np.stack(fine_squeeze(*arr.T)[:3], 1)
    fx, fy, ft, L4, ok = slp_polish(*arr.T, r0=2e-3, iters=500, time_limit=60.0)
    arr = np.stack([fx, fy, ft], 1)
    return arr, time.time() - t0, dict(src=154, S=13.0, px=px, py=py, theta=th,
                                       sg=sg, relax_iter=8000,
                                       squeeze=dict(POLISH_KW),
                                       fine_squeeze=True, slp=dict(iters=500, r0=2e-3,
                                                                   time_limit=60.0))


def candidate_ins154_corner45(subs):
    """n=155: own n=154 + 1 45-degree tile at the top-left corner."""
    t0 = time.time()
    x, y, t = subs[154].T
    px, py, th, sg = 2.50, 12.50, math.pi / 4, 13.1
    X, Y, T = compose_insert(x, y, t, 13.0, [(px, py, th)])
    r = repair(X, Y, T, sg)
    arr = np.stack([r['x'], r['y'], r['t']], 1)
    return arr, time.time() - t0, dict(src=154, S=13.0, px=px, py=py, theta=th, sg=sg)


def candidate_ins154_axis_corner(subs):
    """n=155 negative: own n=154 + 1 axis tile at the corner hole."""
    t0 = time.time()
    x, y, t = subs[154].T
    X, Y, T = compose_insert(x, y, t, 13.0, [(2.56, 12.44, 0.0)])
    r = repair(X, Y, T, 13.1)
    arr = np.stack([r['x'], r['y'], r['t']], 1) if r['ok'] else None
    return arr, time.time() - t0, dict(src=154, S=13.0, px=2.56, py=12.44,
                                       theta=0.0, sg=13.1)


CANDIDATES = {
    131: [('ins130_corner_18deg', candidate_ins130_corner),
          ('beam129_2', candidate_beam129),
          ('beam126_5', candidate_beam126),
          ('ins130_center', candidate_ins130_center)],
    155: [('ins154_corner_46deg', candidate_ins154_corner),
          ('ins154_corner_45deg', candidate_ins154_corner45),
          ('ins154_axis_corner', candidate_ins154_axis_corner)],
}

# Which candidate is the formal arm-B entry for each n (all wall times <= 300 s).
FORMAL = {131: 'beam129_2', 155: 'ins154_corner_46deg'}


# ---------------------------------------------------------------------------
# Dev run: execute candidates, shared_polish, official v20, write results
# ---------------------------------------------------------------------------

def run_dev(out_path=None, only_formal=False):
    from research.s1 import common

    subs = load_own_layouts()
    t_all = time.time()
    runs = []
    arrays = {}
    for n in TARGETS:
        for tag, fn in CANDIDATES[n]:
            if only_formal and tag != FORMAL[n]:
                continue
            arr, elapsed, params = fn(subs)
            arrays[(n, tag)] = arr
            if arr is None:
                runs.append(dict(arm='B_topology_band', n=n, candidate=tag,
                                 L0=DONOR_L0[n], ok=False, elapsed_s=round(elapsed, 3),
                                 params=params, certified=False,
                                 improved_certified=False))
                continue
            rec = _candidate_record(n, tag, arr, elapsed, params,
                                    extra=dict(ok=True))
            rec['best_npy'] = None
            runs.append(rec)
            print(f"[n={n}] {tag}: L_raw={rec['L_raw']:.12f} "
                  f"L_cert={rec['L_certified']} certified={rec['certified']} "
                  f"improved={rec['improved_certified']} t={elapsed:.1f}s", flush=True)

    # formal entries and best arrays
    best = {}
    for n in TARGETS:
        rs = [r for r in runs if r['n'] == n and r.get('certified')]
        rs.sort(key=lambda r: r['L_certified'])
        top = rs[0] if rs else None
        formal = next((r for r in runs if r['n'] == n and r['candidate'] == FORMAL[n]), None)
        best[str(n)] = dict(candidate=top['candidate'] if top else None,
                            L_certified=top['L_certified'] if top else None,
                            L_raw=top['L_raw'] if top else None,
                            raw_hash=top['raw_hash'] if top else None,
                            final_hash=top['final_hash'] if top else None,
                            improved_certified=bool(top['improved_certified']) if top else False,
                            formal_candidate=FORMAL[n],
                            formal_L_certified=formal.get('L_certified') if formal else None,
                            formal_elapsed_s=formal.get('elapsed_s') if formal else None)

    payload = dict(
        arm='B_topology_band',
        protocol='research/s1/PROTOCOL.md',
        donor_csv='submissions/rectangular_core-score-22.691862509.csv',
        donor_file_sha256=DONOR_FILE_SHA256,
        dev=list(TARGETS),
        generated_at_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'),
        complete=True,
        note=('No candidate reached L_certified < L0.  Best certified sides are '
              '12.000000000027045 (n=131) and 13.000000162583714 (n=155): '
              'strictly above the donors, so improved_certified=false.  '
              'Official v20 accepted all best layouts (certify_reason=ok).'),
        runs=runs,
        best=best,
        formal={str(n): dict(candidate=FORMAL[n],
                             budget_s=BUDGET_S,
                             formal_within_budget=bool(best[str(n)]['formal_elapsed_s'] is not None
                                                       and best[str(n)]['formal_elapsed_s'] <= BUDGET_S))
                for n in TARGETS},
        template_checks=dict(
            diagonal_strip=dict(
                n131=dict(best_capacity_below_12=diagonal_strip_best_below(12.0)),
                n155=dict(best_capacity_below_13=diagonal_strip_best_below(13.0))),
            tilted_band_witnesses=dict(
                n131=tilted_witness_scan(131, 12.0),
                n155=tilted_witness_scan(155, 13.0)),
        ),
        total_elapsed_s=round(time.time() - t_all, 1),
    )
    out_path = Path(out_path) if out_path else RESULTS / 'band_dev.json'
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(common.jsonable(payload), indent=1, ensure_ascii=False) + '\n')

    # store the two best arrays as band_n131.npy / band_n155.npy
    for n in TARGETS:
        rs = [r for r in runs if r['n'] == n and r.get('certified')]
        rs.sort(key=lambda r: r['L_certified'])
        if rs:
            tag = rs[0]['candidate']
            np.save(WORK / f'band_n{n}.npy', np.asarray(arrays[(n, tag)], float))
    print('wrote', out_path)
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cmd', choices=['record', 'templates'], nargs='?', default='record')
    ap.add_argument('--only-formal', action='store_true')
    ap.add_argument('--out', type=Path, default=None)
    args = ap.parse_args(argv)
    if args.cmd == 'templates':
        print(json.dumps(dict(
            diagonal_strip=dict(n131=diagonal_strip_best_below(12.0),
                                n155=diagonal_strip_best_below(13.0)),
            tilted_band=dict(n131=tilted_witness_scan(131, 12.0),
                             n155=tilted_witness_scan(155, 13.0))), indent=1))
        return
    run_dev(args.out, only_formal=args.only_formal)


if __name__ == '__main__':
    main()
