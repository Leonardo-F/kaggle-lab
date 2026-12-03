"""Find shared factors in nearby products and build their exact DAGs."""

from collections import Counter
from itertools import combinations, combinations_with_replacement
import json
from math import isqrt, log2
import os
import subprocess

from .common import unpack
from .construct import graph_data, parse_graph, puzzle_data
from .native.build import BUILD_DIR


def near(n, d):
    return (n + d // 2) // d


def rad(a, b):
    return min(4096, max(6, min(a, b) // 50))


def root_round(n, d=1):
    x = isqrt(n // d)
    return x + int(4 * n >= d * (2 * x + 1) ** 2)


def scan(row):
    s, ts, L, R = unpack(row)
    ts = sorted(set(ts) - set(s))
    obs = []
    for t in ts:
        if t >= 4096 and (not obs or t - obs[-1] > max(4, rad(isqrt(t), isqrt(t)) // 2)):
            obs.append(t)
    obs = obs[:22]
    votes = Counter()
    edges = Counter()

    def edge(a, b, w):
        if min(a, b) >= 8 and max(a, b) <= 60 * min(a, b) and (a * b <= L):
            edges[tuple(sorted((a, b)))] += w
            votes[a] += w
            votes[b] += w
    for t in obs:
        for k in range(1, 33):
            a = root_round(t, k)
            if a >= 8 and abs(t - k * a * a) <= k * rad(a, a):
                edge(a, a, 2 if k == 1 else 1)
                for u in obs:
                    b = near(u, a)
                    if abs(u - a * b) <= rad(a, b):
                        edge(a, b, 3)
    for u, v, w in combinations(obs, 3):
        for a0, b0, c0 in ((u, v, w), (u, w, v), (v, w, u)):
            a = root_round(a0 * b0, c0)
            if not 8 <= a <= 10 ** 9:
                continue
            b, c = (near(a0, a), near(b0, a))
            if min(b, c) < 8 or max(a, b, c) > 60 * min(a, b, c):
                continue
            if all((abs(t - x * y) <= rad(x, y) for t, x, y in ((a0, a, b), (b0, a, c), (c0, b, c)))):
                edge(a, b, 4)
                edge(a, c, 4)
                edge(b, c, 4)
    if not edges:
        return []
    models = []
    seen = set()
    for (a, b), v in edges.most_common(16):
        h = {a, b}
        for _ in range(5):
            opts = Counter()
            for x in h:
                for t in obs:
                    y = near(t, x)
                    if y not in h and 8 <= y <= 60 * min(h) and (60 * y >= max(h)) and (abs(t - x * y) <= rad(x, y)):
                        opts[y] += 1
            if not opts:
                break
            y, n = max(opts.items(), key=lambda q: (q[1], votes[q[0]], -q[0]))
            h.add(y)
        hh = tuple(sorted(h))
        if len(hh) < 2 or hh in seen:
            continue
        seen.add(hh)
        recipes = {}
        for a, b in combinations_with_replacement(hh, 2):
            p = a * b
            if p > L:
                continue
            for t in ts:
                k = near(t, p)
                if not 1 <= k <= 10 ** 9 or k * p > L:
                    continue
                r = t - k * p
                d = near(abs(r), k) * (1 if r >= 0 else -1)
                e = r - k * d
                for dd, ee in ((0, r), (d, e)):
                    if abs(dd) > rad(a, b) or abs(ee) > rad(a, b):
                        continue
                    q = p + dd
                    if not 1 <= q <= L or not 1 <= q * k <= L:
                        continue
                    if t != k * q + ee:
                        raise AssertionError
                    uncertainty = min(rad(a, b) * (1 + k), rad(a, b) * (2 * rad(a, b) + 1))
                    info = log2(p / (2 * uncertainty + 1))
                    if info < 3.5:
                        continue
                    rec = (a, b, k, dd, ee)
                    fit = info + 2 * (k == 1) + 0.5 * (dd == ee == 0)
                    recipes.setdefault(t, {})[rec] = fit
        hits = {t: sorted(r, key=lambda z: (r[z], -sum((abs(x).bit_length() for x in z[2:]))), reverse=True)[:4] for t, r in recipes.items()}
        direct = sum((any((z[2] == 1 for z in rr)) for rr in hits.values()))
        if len(hits) < 4 or direct < 2:
            continue
        fit = sum((max(recipes[t].values()) for t in hits)) - 11 * len(hh)
        models.append((fit, hh, hits))
    return sorted(models, key=lambda m: (m[0], len(m[2])), reverse=True)[:3]


def raw_graph(row, targets, prefix=None, timeout=20):
    """Construct the requested values with the frozen Bloom settings."""
    puzzle = dict(row, targets=json.dumps(targets))
    args = [str(BUILD_DIR / "bloom"), "6", "3", "2", "1909"]
    data = puzzle_data(puzzle)
    if prefix is not None:
        args.append("resume")
        data += f"\n{len(prefix)}\n" + graph_data(prefix)
    result = subprocess.run(args, input=data, capture_output=True, text=True, check=True,
                            timeout=timeout, env=dict(os.environ, SANTA_PROFILE="0"))
    return parse_graph(result.stdout)


def ordered_subgraph(g, targets, s):
    out = {}
    visiting = set()

    def visit(v):
        if v in s or v in out:
            return
        if v in visiting:
            raise ValueError('cycle')
        visiting.add(v)
        o, a, b = g[v]
        visit(a)
        visit(b)
        out[v] = (o, a, b)
        visiting.remove(v)
    for t in targets:
        visit(t)
    return out


def ingredients(z):
    a, b, k, d, e = z
    return {x for x in (a, b, k if k > 1 else 0, abs(d), abs(e)) if x}


def recipe(z):
    a, b, k, d, e = z
    g = {}
    p = a * b
    g[p] = ('*', a, b)
    if d:
        g[p + d] = ('+' if d > 0 else '-', p, abs(d))
        p += d
    if k != 1:
        g[p * k] = ('*', p, k)
        p *= k
    if e:
        g[p + e] = ('+' if e > 0 else '-', p, abs(e))
    return g


def fit_prefix(row, model):
    """Reconstructed fit-only control: pay every selected recipe's ingredients."""
    s, ts, L, R = unpack(row)
    s = set(s)
    _, h, hits = model
    chosen = [rr[0] for rr in hits.values()]
    vals = set().union(*(ingredients(z) for z in chosen)) - s
    ig = raw_graph(row, sorted(vals))
    g = ig.copy()
    for z in chosen:
        for v, r in recipe(z).items():
            if v not in s:
                g.setdefault(v, r)
    prefix = ordered_subgraph(g, hits, s)
    return raw_graph(row, ts, prefix)
