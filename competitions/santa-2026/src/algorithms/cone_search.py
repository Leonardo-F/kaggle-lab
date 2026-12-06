"""Frozen R09 single-recipe rewrites and two-level helper search."""

from collections import Counter, defaultdict
import random
import time

from . import cone_graph as c

GREEDY_CATALOG_HELPER_CAP = 64


def prepare(q, g):
    s, t, L, R = q
    vals = sorted(set(s) | set(g))
    vs = set(vals)
    alt = defaultdict(list)
    bridges = defaultdict(list)
    aux = {}
    for v in sorted(g):
        for x in vals:
            if x == v:
                continue
            cand = [(v - x, ('+', x, v - x)), (v + x, ('-', v + x, x)), (x - v, ('-', x, x - v)), (v * x, ('/', v * x, x))]
            if v % x == 0:
                cand.append((v // x, ('*', x, v // x)))
            if x % v == 0:
                cand.append((x // v, ('/', x, x // v)))
            for z, rep in cand:
                if 0 < z <= L and z not in vs and (z != v):
                    bridges[z].append((v, rep))
    for i, a in enumerate(vals):
        for b in vals[i:]:
            for v, r in c.reps(a, b, L):
                if v in g and v not in r[1:] and (r != g[v]):
                    alt[v].append(r)
                if v in bridges and v not in aux:
                    aux[v] = r
    ranked = sorted(aux, key=lambda z: (-len({v for v, _ in bridges[z]}), z))[:GREEDY_CATALOG_HELPER_CAP]
    return (dict(alt), [(z, aux[z], bridges[z]) for z in ranked])


def greedy(q, base, seconds, seed):
    """Try the archived greedy arm's alternative producers in its seeded order."""
    graph, order = c.graph(q, base)
    alternatives, _ = prepare(q, graph)
    rng = random.Random(seed)
    topo = c.reachable(q, graph)
    best = base
    start = time.process_time()
    keys = list(alternatives)
    scheduled = c.schedule(q, graph, order, topo)
    if scheduled is not None and len(scheduled) < len(best):
        c.replay(q, scheduled)
        best = scheduled
    while keys and time.process_time() - start < seconds:
        candidate = graph.copy()
        value = rng.choice(keys)
        candidate[value] = rng.choice(alternatives[value])
        if value not in topo:
            continue
        reached = c.reachable(q, candidate)
        if reached is None or len(reached) > len(topo):
            continue
        scheduled = c.schedule(q, candidate, order, reached)
        if scheduled is None:
            continue
        c.replay(q, scheduled)
        graph, topo = candidate, reached
        if len(scheduled) < len(best):
            best = scheduled
    return best


def search_gain(q, base, seconds):
    start = time.process_time()
    best = base
    stats = Counter()
    roots = set(q[0])
    targets = set(q[1])
    g, order = c.graph(q, base)
    while time.process_time() - start < seconds:
        topo = c.reachable(q, g)
        g = {v: g[v] for v in topo}
        vs = sorted(roots | set(g))
        bits = {v: 1 << i for i, v in enumerate(vs)}
        anc = {v: bits[v] for v in roots}
        uses = Counter((a for v in topo for a in set(g[v][1:])))
        for v in topo:
            _, a, b = g[v]
            anc[v] = bits[v] | anc[a] | anc[b]
        cones = {}
        for v in topo:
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
            if mask:
                cones[v] = mask
        if not cones:
            break
        inv = defaultdict(set)
        cands = []
        L = q[2]

        def score(v, r, extra=None, er=None):
            dep = 0
            for a in r[1:]:
                if a == extra:
                    dep |= anc[er[1]] | anc[er[2]]
                else:
                    dep |= anc[a]
            if dep & bits[v]:
                return
            gain = (cones[v] & ~dep).bit_count() - (extra is not None)
            if gain > 0:
                cands.append((gain, v, r, extra, er))
                stats['positive'] += 1
        for v, mask in cones.items():
            for x in vs:
                if anc[x] & bits[v]:
                    continue
                opts = [(v - x, ('+', x, v - x)), (v + x, ('-', v + x, x)), (x - v, ('-', x, x - v)), (v * x, ('/', v * x, x))]
                if v % x == 0:
                    opts.append((v // x, ('*', x, v // x)))
                if x % v == 0:
                    opts.append((x // v, ('/', x, x // v)))
                for z, r in opts:
                    if not 0 < z <= L or z == v:
                        continue
                    if z in anc:
                        score(v, r)
                    elif mask.bit_count() >= 2 and (mask & ~anc[x]).bit_count() >= 2:
                        inv[z].add((v, r))
        for i, a in enumerate(vs):
            for b in vs[i:]:
                for z, r in c.reps(a, b, L):
                    if z in inv:
                        for v, rr in inv[z]:
                            score(v, rr, z, r)
            if time.process_time() - start >= seconds:
                break
        if not cands:
            break
        accepted = False
        for gain, v, r, z, er in sorted(cands, key=lambda x: (-x[0], x[1], x[2], x[3] or 0, x[4] or ())):
            h = g.copy()
            h[v] = r
            if z is not None:
                h[z] = er
            nt = c.reachable(q, h)
            assert nt is not None
            if len(nt) >= len(best):
                continue
            p = c.schedule(q, h, order, nt)
            if p is None:
                stats['schedule_fail'] += 1
                continue
            c.replay(q, p)
            best = p
            g = h
            stats['updates'] += 1
            stats['helper_updates'] += z is not None
            accepted = True
            break
        if not accepted:
            break
    return (best, time.process_time() - start, dict(stats))


def search_two_level(q, base, seconds):
    start = time.process_time()
    end = start + seconds
    best = base
    stats = Counter()
    roots = set(q[0])
    targets = set(q[1])
    L = q[2]
    g, order = c.graph(q, base)
    while time.process_time() < end:
        topo = c.reachable(q, g)
        g = {v: g[v] for v in topo}
        vs = sorted(roots | set(g))
        bits = {v: 1 << i for i, v in enumerate(vs)}
        anc = {v: bits[v] for v in roots}
        uses = Counter((a for v in topo for a in set(g[v][1:])))
        for v in topo:
            _, a, b = g[v]
            anc[v] = bits[v] | anc[a] | anc[b]
        cones = {}
        for v in topo:
            cnt = Counter()
            que = [v]
            mask = 0
            for u in que:
                for a in set(g[u][1:]):
                    if a not in g or a in targets:
                        continue
                    cnt[a] += 1
                    if cnt[a] == uses[a]:
                        mask |= bits[a]
                        que.append(a)
            if mask.bit_count() >= 3:
                cones[v] = mask
        if not cones:
            break
        pool = defaultdict(list)
        for i, a in enumerate(vs):
            if time.process_time() >= end:
                break
            for b in vs[i:]:
                for w, r in c.reps(a, b, L):
                    if w not in anc:
                        pool[w].append((r, anc[a] | anc[b]))
        winner = None
        bestlen = len(best)
        for v, mask in sorted(cones.items(), key=lambda x: (-x[1].bit_count(), x[0])):
            if time.process_time() >= end:
                break
            avoid = bits[v]
            need = mask.bit_count() - 3
            safe = [a for a in vs if not anc[a] & avoid and (anc[a] & mask).bit_count() <= need]
            bydep = sorted(safe, key=lambda a: (anc[a].bit_count(), a))
            bydist = sorted(safe, key=lambda a: (abs(a - v), a))
            rng = random.Random(v + len(best))
            sh = safe.copy()
            rng.shuffle(sh)
            xs = list(dict.fromkeys(bydep[:20] + bydist[:16] + sh[:20]))
            ys = list(dict.fromkeys(bydep[:30] + bydist[:12] + sh[:22]))
            stats['cones'] += 1
            for x in xs:
                if time.process_time() >= end:
                    break
                for z, r in c.inverse(v, x):
                    if not 0 < z <= L or z in anc or z == v:
                        continue
                    xd = anc[x]
                    for y in ys:
                        dep = xd | anc[y]
                        if (dep & mask).bit_count() > need:
                            continue
                        for w, rz in c.inverse(z, y):
                            if w == z or w not in pool:
                                continue
                            for rw, wd in pool[w]:
                                if wd & avoid or ((dep | wd) & mask).bit_count() > need:
                                    continue
                                h = g.copy()
                                h[v] = r
                                h[z] = rz
                                h[w] = rw
                                nt = c.reachable(q, h)
                                stats['evaluated'] += 1
                                if nt is None or len(nt) >= bestlen:
                                    continue
                                p = c.schedule(q, h, order, nt)
                                if p is None:
                                    stats['schedule_fail'] += 1
                                    continue
                                c.replay(q, p)
                                winner = (h, p)
                                bestlen = len(p)
                                stats['positive'] += 1
            if winner is not None:
                break
        if winner is None:
            break
        g, best = winner
        stats['updates'] += 1
    return (best, time.process_time() - start, dict(stats))
