"""Restricted R09 MILP for recipe selection in a fixed topological order."""

from collections import Counter, defaultdict
import time
import warnings

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from . import cone_graph as c


def search_fixed_order(q, base, seconds):
    start = time.process_time()
    stats = Counter()
    roots = set(q[0])
    targets = set(q[1])
    L = q[2]
    g, order = c.graph(q, base)
    topo = c.reachable(q, g)
    g = {v: g[v] for v in topo}
    old = sorted(g, key=order.get)
    vs = sorted(roots) + old
    rank = {v: i for i, v in enumerate(vs)}
    bits = {v: 1 << i for i, v in enumerate(vs)}
    anc = {v: bits[v] for v in roots}
    uses = Counter((a for v in old for a in set(g[v][1:])))
    for v in old:
        _, a, b = g[v]
        anc[v] = bits[v] | anc[a] | anc[b]
    cones = {}
    for v in old:
        cnt = Counter()
        queue = [v]
        mask = 0
        for u in queue:
            for a in set(g[u][1:]):
                if a not in g or a in targets:
                    continue
                cnt[a] += 1
                if cnt[a] == uses[a]:
                    mask |= bits[a]
                    queue.append(a)
        cones[v] = mask
    pool = {}
    direct = {v: {g[v]} for v in old}
    for j, b in enumerate(vs):
        for a in vs[:j + 1]:
            x, y = sorted((a, b))
            for z, r in c.reps(x, y, L):
                if z in rank:
                    if z in g and rank[z] > j:
                        direct[z].add(r)
                elif z not in pool:
                    pool[z] = (j, r, anc[a] | anc[b])
    links = defaultdict(dict)
    for v in old:
        for x in vs[:rank[v]]:
            for z, r in c.inverse(v, x):
                if z not in pool or pool[z][0] >= rank[v]:
                    continue
                j, rep, dep = pool[z]
                d = dep | anc[x]
                gain = (cones[v] & ~d).bit_count()
                score = gain + sum((a in g and a not in targets and (not d & bits[a]) for a in set(g[v][1:]))) * 0.25
                if score <= 0:
                    continue
                zlinks = links[z]
                prev = zlinks.get(v)
                if prev is None or score > prev[0]:
                    zlinks[v] = (score, r)
    chosen = sorted(links, key=lambda z: (-sum((x[0] for x in links[z].values())), -len(links[z]), pool[z][0], z))[:96]
    for z in chosen:
        direct[z] = {pool[z][1]}
        for v, (_, r) in links[z].items():
            direct[v].add(r)
    nodes = old + chosen
    idx = {v: i for i, v in enumerate(nodes)}
    recipes = []
    for v in nodes:
        for r in sorted(direct[v]):
            recipes.append((v, r))
    n = len(nodes)
    N = n + len(recipes)
    obj = np.zeros(N)
    obj[:n] = 1
    lo = np.zeros(N)
    hi = np.ones(N)
    for v in targets - roots:
        lo[idx[v]] = 1
    rr = list(range(n))
    cc = list(range(n))
    vv = [-1.0] * n
    lb = [0.0] * n
    ub = [0.0] * n
    for i, (v, r) in enumerate(recipes, n):
        rr.append(idx[v])
        cc.append(i)
        vv.append(1.0)
        for a in set(r[1:]) - roots:
            k = len(lb)
            rr.extend((k, k))
            cc.extend((i, idx[a]))
            vv.extend((1.0, -1.0))
            lb.append(-np.inf)
            ub.append(0.0)
    k = len(lb)
    rr.extend([k] * n)
    cc.extend(range(n))
    vv.extend([1.0] * n)
    lb.append(-np.inf)
    ub.append(float(len(base)))
    A = coo_matrix((vv, (rr, cc)), shape=(len(lb), N)).tocsc()
    stats.update(nodes=n, recipes=len(recipes), helpers=len(chosen))
    remaining = max(0.03, seconds - (time.process_time() - start))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)
        res = milp(obj, integrality=np.ones(N), bounds=Bounds(lo, hi), constraints=LinearConstraint(A, lb, ub), options={'time_limit': remaining, 'threads': 1, 'mip_rel_gap': 0.0})
    stats['status'] = int(res.status)
    if res.x is not None:
        h = {v: r for i, (v, r) in enumerate(recipes, n) if res.x[i] > 0.5}
        nt = c.reachable(q, h)
        if nt is not None and len(nt) < len(base):
            p = c.schedule(q, h, order, nt)
            if p is not None:
                c.replay(q, p)
                stats['updates'] = 1
                return (p, time.process_time() - start, dict(stats))
            stats['schedule_fail'] = 1
    return (base, time.process_time() - start, dict(stats))
