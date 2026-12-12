"""Improve scheduling priorities without assigning any physical register."""

import random

from .cone_graph import reachable


def weave(orders, deps, initial, registers):
    """Minimize a pressure penalty over all legal merges of two fixed orders.

    Values are single-bit IDs. The boundary after (i,j) depends only on the
    two prefixes. The incoming transition still needs a write slot, even if
    the result itself is immediately dead. A feasible order beats every
    infeasible one. A failed merge may seed the next partition.
    """
    a, b = orders
    n, m = len(a), len(b)
    penalty = (n+m+1) * (len(deps) + initial.bit_count() + 1)
    infinity = penalty**3 + 1

    def masks(seq):
        produced = [initial]
        for x in seq:
            produced.append(produced[-1] | x)
        used = [0] * len(produced)
        for i in range(len(seq)-1, -1, -1):
            used[i] = used[i+1] | deps[seq[i]]
        return produced, used

    left, pending_a = masks(a)
    right, pending_b = masks(b)
    previous = [infinity] * (m+1)
    take_a = [bytearray(m+1) for _ in left]
    for i, prefix in enumerate(left):
        current = [infinity] * (m+1)
        if not i:
            current[0] = 0
        for j in range(int(i == 0), m+1):
            written = prefix | right[j]
            live = written & (pending_a[i] | pending_b[j])
            size = live.bit_count()
            if i and previous[j] < infinity and not deps[a[i-1]] & ~written:
                peak = size + int(not (a[i-1] & live))
                current[j] = previous[j] + size + penalty * max(0, peak-registers)
                take_a[i][j] = 1
            if j and current[j-1] < infinity and not deps[b[j-1]] & ~written:
                peak = size + int(not (b[j-1] & live))
                cost = current[j-1] + size + penalty * max(0, peak-registers)
                if cost < current[j]:
                    current[j] = cost
                    take_a[i][j] = 0
        previous = current
    if previous[m] == infinity:
        raise ValueError("no topological interleaving")
    order = []
    i, j = n, m
    while i or j:
        if take_a[i][j]:
            i -= 1
            order.append(a[i])
        else:
            j -= 1
            order.append(b[j])
    return list(reversed(order)), previous[m] < penalty


def interleave_priorities(q, g, anchors, rounds=8):
    """Split an anchored topological order and reoptimize it several times."""
    if len(g) > 512:
        return None
    ordered = reachable((q[0], [x for x in anchors if x in g], *q[2:]), g)
    if ordered is None or len(ordered) != len(g):
        return None
    starts = list(dict.fromkeys(q[0]))
    values = starts + ordered
    bits = {v: 1 << i for i, v in enumerate(values)}
    deps = {bits[v]: bits[x] | bits[y] for v, (_, x, y) in g.items()}
    initial = (1 << len(starts))-1
    order = [bits[v] for v in ordered]
    rng = random.Random(21001)
    for k in range(rounds):
        parts = ([], [])
        block = (8, 1, 17, 4)[k % 4]
        for i, x in enumerate(order):
            if i % block == 0:
                side = i//block % 2 if k < 4 else rng.randrange(2)
            parts[side].append(x)
        order, feasible = weave(parts, deps, initial, q[3])
        if feasible:
            return {values[x.bit_length()-1]: i for i, x in enumerate(order)}
    return None
