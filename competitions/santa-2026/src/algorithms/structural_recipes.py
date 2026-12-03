"""Choose and construct joint recipes for multiple targets."""

from math import log2

from .common import unpack
from .structural import ingredients, near, ordered_subgraph, raw_graph, recipe


def menus(row, models, clusters=True):
    ss, tt, L, R = unpack(row)
    s = set(ss)
    ts = sorted(set(tt) - s)
    T = set(ts)
    opts = {}

    def add(t, leaves, g, info):
        if t not in g or any((x >= t and x in T for x in leaves)):
            return
        if any((not 1 <= v <= L for v in set(g) | set(leaves))):
            return
        key = (tuple(sorted(leaves)), tuple(sorted(g.items())))
        opts.setdefault(t, {})[key] = (frozenset(leaves), g, info)
    for fit, h, hits in [m for m in models if m[0] >= 30 and len(m[2]) >= 6][:2]:
        for t, rr in hits.items():
            for a, b, k, d, e in rr:
                z = (a, b, k, d, e)
                add(t, ingredients(z), recipe(z), fit / len(hits))
                if d == 0 and k > 1:
                    for x, y in ((a, b), (b, a)):
                        if y * k > L:
                            continue
                        g = {y * k: ('*', y, k), x * y * k: ('*', x, y * k)}
                        if e:
                            g[t] = ('+' if e > 0 else '-', x * y * k, abs(e))
                        add(t, {x, y, k, *([abs(e)] if e else [])}, g, fit / len(hits))
    structural = set(opts)
    if clusters:
        for j, t in enumerate(ts):
            for u in ts[:j]:
                if u < 4096:
                    continue
                k = near(t, u)
                if not 1 <= k <= 10 ** 7:
                    continue
                r = t - u * k
                d = near(abs(r), k) * (1 if r >= 0 else -1)
                e = r - k * d
                for dd, ee in ((0, r), (d, e)):
                    if abs(dd) > 4096 or abs(ee) > 4096:
                        continue
                    if not 1 <= u + dd <= L or not 1 <= (u + dd) * k <= L:
                        continue
                    info = log2(u / (2 * min(4096 * (k + 1), 4096 * 8193) + 1))
                    if info < 8:
                        continue
                    assert t == k * (u + dd) + ee
                    l = {u}
                    g = {}
                    p = u
                    if dd:
                        g[p + dd] = ('+' if dd > 0 else '-', p, abs(dd))
                        p += dd
                        l.add(abs(dd))
                    if k != 1:
                        g[p * k] = ('*', p, k)
                        p *= k
                        l.add(k)
                    if ee:
                        g[p + ee] = ('+' if ee > 0 else '-', p, abs(ee))
                        l.add(abs(ee))
                    add(t, l, g, info)
    return (opts, structural)


def plan_cost(row, plans):
    s = set(unpack(row)[0])
    leaves = set()
    nodes = set()
    for l, g, _ in plans.values():
        leaves.update(l)
        nodes.update(g)
    leaves -= s | nodes
    known = s | leaves

    def weight(v):
        return max(1.0, (v.bit_length() - 3) / 3.3)
    score = 0.0
    for v in leaves:
        c = weight(v)
        for k in range(2, 17):
            if v % k == 0 and v // k in known:
                c = min(c, 1 + (0 if k in known else weight(k)))
        score += c
    return score + len(nodes - s)


def choose(row, opts):
    opts = {t: list(o.values()) for t, o in opts.items()}
    out = {t: min(opts[t], key=lambda z: (plan_cost(row, {t: z}), -z[2])) for t in sorted(opts)}
    for i in range(3):
        changed = 0
        for t in sorted(opts, reverse=bool(i % 2)):
            old = out[t]
            best = old
            cost = plan_cost(row, out)
            for z in opts[t]:
                out[t] = z
                c = plan_cost(row, out)
                if c < cost - 1e-09:
                    best = z
                    cost = c
            out[t] = best
            changed += best != old
        if not changed:
            break
    return out


def construct(row, plans):
    s, ts, L, R = unpack(row)
    s = set(s)
    leaves = set()
    nodes = set()
    for l, g, _ in plans.values():
        leaves.update(l)
        nodes.update(g)
    leaves -= s | nodes
    graph = raw_graph(row, sorted(leaves)) if leaves else {}
    pending = []
    for t, (l, g, _) in sorted(plans.items()):
        pending.extend(g.items())
    known = s | set(graph)
    while pending:
        rest = []
        n = 0
        for v, (o, a, b) in pending:
            if v in known:
                continue
            if a in known and b in known:
                graph[v] = (o, a, b)
                known.add(v)
                n += 1
            else:
                rest.append((v, (o, a, b)))
        if not n and rest:
            raise ValueError('joint plans not reachable')
        pending = rest
    prefix = ordered_subgraph(graph, plans, s)
    return raw_graph(row, ts, prefix)
