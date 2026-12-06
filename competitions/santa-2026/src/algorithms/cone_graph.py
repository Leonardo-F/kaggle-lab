"""Frozen cone-rewrite DAG representation and no-spill register scheduling."""

from collections import Counter, defaultdict

from .common import arithmetic as calc


def replay(q, p):
    s, t, L, R = q
    regs = list(s) + [None] * (R - len(s))
    seen = set(s)
    for op, a, b, d in p:
        if not all((type(i) == int and 0 <= i < R for i in (a, b, d))):
            raise ValueError('register')
        x, y = (regs[a], regs[b])
        if x is None or y is None:
            raise ValueError('uninitialized')
        v = calc(op, x, y)
        if not 0 < v <= L:
            raise ValueError('range')
        regs[d] = v
        seen.add(v)
    if not set(t) <= seen:
        raise ValueError('targets')
    return True


def graph(q, p):
    s, t, L, R = q
    regs = list(s) + [None] * (R - len(s))
    g = {}
    order = {v: i - len(s) for i, v in enumerate(s)}
    for i, (op, a, b, d) in enumerate(p):
        x, y = (regs[a], regs[b])
        v = calc(op, x, y)
        if v not in order:
            g[v] = (op, x, y)
            order[v] = i
        regs[d] = v
    return (g, order)


def reachable(q, g):
    roots = set(q[0])
    visited = set()
    active = set()
    topo = []

    def visit(v):
        if v in roots or v in visited:
            return
        if v in active or v not in g:
            raise ValueError('cycle or missing')
        active.add(v)
        _, x, y = g[v]
        visit(x)
        visit(y)
        active.remove(v)
        visited.add(v)
        topo.append(v)
    try:
        for v in q[1]:
            visit(v)
    except (ValueError, RecursionError):
        return None
    return topo


def schedule(q, g, order, topo=None):
    s, t, L, R = q
    topo = reachable(q, g) if topo is None else topo
    if topo is None:
        return None
    needs = Counter((a for v in topo for a in set(g[v][1:])))
    nodes = set(topo)
    children = defaultdict(list)
    indeg = {v: 0 for v in topo}
    for v in topo:
        for a in set(g[v][1:]):
            if a in nodes:
                children[a].append(v)
                indeg[v] += 1
    for mode in (0, 1):
        rem = needs.copy()
        reg = {v: i for i, v in reversed(list(enumerate(s))) if rem[v]}
        free = set(range(R)) - set(reg.values())
        deg = indeg.copy()
        ready = {v for v in topo if not deg[v]}
        out = []
        while ready:
            if mode == 0:
                v = min(ready, key=lambda a: (order.get(a, 10 ** 8), a))
            else:
                v = min(ready, key=lambda a: (-sum((rem[x] == 1 for x in set(g[a][1:]))), order.get(a, 10 ** 8), a))
            ready.remove(v)
            op, x, y = g[v]
            a, b = (reg[x], reg[y])
            for u in {x, y}:
                rem[u] -= 1
                if not rem[u]:
                    free.add(reg.pop(u))
            if not free:
                break
            d = min(free)
            out.append([op, a, b, d])
            if rem[v]:
                reg[v] = d
                free.remove(d)
            for u in children[v]:
                deg[u] -= 1
                if not deg[u]:
                    ready.add(u)
        if len(out) == len(topo):
            return out
    return None


def reps(a, b, L):
    if a + b <= L:
        yield (a + b, ('+', a, b))
    if a * b <= L:
        yield (a * b, ('*', a, b))
    if b > a:
        yield (b - a, ('-', b, a))
    if b % a == 0:
        yield (b // a, ('/', b, a))


def inverse(v, x):
    yield (v - x, ('+', x, v - x))
    yield (v + x, ('-', v + x, x))
    yield (x - v, ('-', x, x - v))
    yield (v * x, ('/', v * x, x))
    if v % x == 0:
        yield (v // x, ('*', x, v // x))
    if x % v == 0:
        yield (x // v, ('/', x, x // v))
