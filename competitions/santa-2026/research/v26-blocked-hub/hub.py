#!/usr/bin/env python3
"""v26 blocked-hub prototype: one newly synthesized intermediate value.

Hypothesis: an old value x is kept alive by its consumers (external references
outside an originally too-expensive replacement).  Can ONE new value h,
synthesised from surviving values but absent from BOTH input programs' value
sets, replace x in all those consumers and let x's old private ancestors
disappear?

Two deterministic phases (see README for the exact rules):

  phase 1  blocked hub:  x with >=2 direct consumers; build the intersection
           of one-step h candidates for every consumer not derivable from B.
  phase 2  single value: every value v gets an alternative one-new-value
           last decomposition from B.

All reachability / acyclicity, the stock no-spill scheduler and replay are
inside the caller's CPU budget.  ``allow_new=False`` is the matched control:
the identical enumeration but h must already be a value of one of the two input
programs, so no new intermediate value can be created.
"""
from __future__ import annotations

import json
import time
from collections import defaultdict

from algorithms import cone_graph as cg
from algorithms.common import unpack


# ---------------------------------------------------------------------------
# arithmetic helpers (ordered canonical recipes)
# ---------------------------------------------------------------------------
def derive(a, b, t, L):
    """Return the first canonical recipe producing t from operands a,b."""
    if a + b == t:
        return ("+", a, b)
    if a * b == t:
        return ("*", a, b)
    if a - b == t:
        return ("-", a, b)
    if b - a == t:
        return ("-", b, a)
    if b and a % b == 0 and a // b == t:
        return ("/", a, b)
    if a and b % a == 0 and b // a == t:
        return ("/", b, a)
    return None


def inverse_candidates(t, u, L):
    """All w (positive, != t,u) for which t = op(u,w) or op(w,u) for some op."""
    out = set()
    if 0 < t - u:
        out.add(t - u)
    if 0 < u - t:
        out.add(u - t)
    if t + u <= L:
        out.add(t + u)
    if u and t % u == 0:
        out.add(t // u)
    if t and u % t == 0:
        out.add(u // t)
    if t * u <= L:
        out.add(t * u)
    out.discard(0)
    out.discard(t)
    out.discard(u)
    return out


def op_results(a, b, L):
    out = set()
    if a + b <= L:
        out.add(a + b)
    if a * b <= L:
        out.add(a * b)
    if b > a:
        out.add(b - a)
    if a and b % a == 0:
        out.add(b // a)
    return out


def can_derive(t, allowed, L):
    """Find a recipe for t with both operands in allowed (uses inverse lookup)."""
    for a in allowed:
        for w in inverse_candidates(t, a, L):
            if w in allowed:
                d = derive(a, w, t, L)
                if d is not None:
                    return d
        d = derive(a, a, t, L)
        if d is not None:
            return d
    return None


def one_step_map(U, L):
    """value -> one canonical derivation with both operands in U (sorted)."""
    vals = sorted(U)
    out = {}
    for i, a in enumerate(vals):
        for b in vals[i:]:
            for z in op_results(a, b, L):
                if z not in out:
                    d = derive(a, b, z, L)
                    if d is not None:
                        out[z] = d
    return out


# ---------------------------------------------------------------------------
# graph operations
# ---------------------------------------------------------------------------
def prepare(q, program):
    g, order = cg.graph(q, program)
    topo = cg.reachable(q, g)
    if topo is None or len(topo) != len(g):
        raise ValueError("baseline graph is not a closed acyclic value graph")
    return g, order


def make_program(q, g, order, topo):
    """Stock no-spill scheduler, with a second order as a fallback. None on fail."""
    sched = cg.schedule(q, g, order, topo)
    if sched is None:
        alt = {v: i for i, v in enumerate(topo)}
        sched = cg.schedule(q, g, alt, topo)
    if sched is None:
        return None
    cg.replay(q, sched)
    return sched


def ancestors(g, v):
    seen = set()
    stack = [v]
    while stack:
        x = stack.pop()
        if x in seen or x not in g:
            continue
        seen.add(x)
        _, a, b = g[x]
        if a in g:
            stack.append(a)
        if b in g:
            stack.append(b)
    return seen


def graft(q, g, o, v):
    """Replace v's recipe by donor o[v] and recursively import missing donor values."""
    starts = set(q[0])
    ng = dict(g)
    ng[v] = o[v]
    stack = list(o[v][1:])
    added = set()
    while stack:
        u = stack.pop()
        if u in ng or u in starts:
            continue
        if u not in o:
            return None, None
        ng[u] = o[u]
        added.add(u)
        stack.extend(o[u][1:])
    topo = cg.reachable(q, ng)
    return ng, topo


def blocker_stats(q, g, o):
    """Pre-registered counts of external references blocking old-node deletion.

    For each shared value v with two different recipes we graft o[v] and its
    donor-only ancestor closure onto H.  ``anc`` is H's old ancestor closure
    of v.  Old values of anc that remain needed after the graft are the ones
    still kept alive by other references; we count direct consumers in the
    resulting graph that are outside anc as the external references.  Also
    record the simpler out-degree blocker count over the whole H graph.
    """
    S = set(g)
    starts = set(q[0])
    cons = defaultdict(set)
    for w, (_, a, b) in g.items():
        if a in S:
            cons[a].add(w)
        if b in S:
            cons[b].add(w)
    out = {
        "values": len(S),
        "consumers_multi": sum(1 for x in S if len(cons[x]) >= 2),
        "blocked_extra_refs": sum(max(0, len(cons[x]) - 1) for x in S),
        "max_consumers": max((len(cons[x]) for x in S), default=0),
        "graft_candidates": 0,
        "graft_cycles": 0,
        "graft_smaller": 0,
        "graft_net_positive": 0,
        "graft_blocked_nodes": 0,
        "graft_external_refs": 0,
    }
    shared = [v for v in S if v in o and o[v] != g[v]]
    out["graft_candidates"] = len(shared)
    for v in shared:
        ng, topo = graft(q, g, o, v)
        if ng is None or topo is None:
            out["graft_cycles"] += 1
            continue
        newset = set(topo)
        if len(newset) < len(S):
            out["graft_smaller"] += 1
            out["graft_net_positive"] += 1
        anc = ancestors(g, v)
        retained = (anc & newset) - {v}
        # direct consumers outside the replaced old ancestor closure
        ext = sum(
            1 for u in retained for c in cons.get(u, set())
            if c in newset and c not in anc and c not in g.get(v, ())[1:]
        )
        out["graft_blocked_nodes"] += len(retained)
        out["graft_external_refs"] += ext
    return out


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------
class Search:
    def __init__(self, q, program, donor_program, allow_new, deadline):
        self.q = q
        self.program = program
        self.donor = donor_program
        self.allow_new = allow_new
        self.deadline = deadline  # time.process_time() instant
        self.g, self.order = prepare(q, program)
        self.S = set(self.g)
        self.starts = set(q[0])
        self.L = q[2]
        self.union = set(self.S)
        if donor_program is not None:
            self.union |= set(cg.graph(q, donor_program)[0])
        self.n = len(self.S)
        self.best = list(program)
        self.rewrites = []
        self.evaluated = 0
        self.size_wins = 0
        self.schedule_fails = 0
        self.replay_fails = 0
        self.stop = False
        self.cons = defaultdict(set)
        for w, (_, a, b) in self.g.items():
            if a in self.S:
                self.cons[a].add(w)
            if b in self.S:
                self.cons[b].add(w)

    # -- admission and full-graph evaluation ---------------------------------
    def allowed_h(self, h):
        if h in self.starts:
            return False
        return (h not in self.union) if self.allow_new else (h in self.union)

    def consider(self, gg, change, h, kind):
        """Evaluate a complete graph candidate.  Never raises on rejected data."""
        if self.stop:
            return False
        self.evaluated += 1
        topo = cg.reachable(self.q, gg)
        if topo is None or len(topo) >= self.n:
            return False
        self.size_wins += 1
        program = make_program(self.q, gg, self.order, topo)
        if program is None:
            self.schedule_fails += 1
            return False
        try:
            cg.replay(self.q, program)
        except Exception:
            self.replay_fails += 1
            return False
        if len(program) < len(self.best):
            self.best = program
            self.rewrites.append({
                "kind": kind,
                "new_value": h,
                "h_derivation": list(gg[h]) if h is not None else None,
                "changed_recipes": [
                    {"value": int(v), "old": list(self.g[v]), "new": list(gg[v])}
                    for v in change
                ],
                "new_value_derivation": (
                    {"value": int(h), "recipe": list(gg[h])} if h is not None and h not in self.g else None
                ),
                "old_length": self.n,
                "new_length": len(program),
            })
            return True
        return False

    # -- phase 1: blocked multi-consumer hub ---------------------------------
    def phase1(self):
        multi = sorted((x for x in self.cons if len(self.cons[x]) >= 2),
                       key=lambda v: (-len(self.cons[v]), v))
        for x in multi:
            if self.stop:
                return
            C = sorted(self.cons[x])
            B = (self.S - {x}) | self.starts
            free = {}
            required = []
            for c in C:
                f = can_derive(c, B, self.L)
                if f is not None:
                    free[c] = f
                    continue
                hs = set()
                for b in B:
                    hs.update(inverse_candidates(c, b, self.L))
                hs -= B
                if not hs:
                    required = None
                    break
                required.append((c, hs))
            if required is None:
                continue
            if not required:
                # All consumers derivable from B without h: pure union rewrite
                # (no new intermediate).  Test it as one graph candidate.
                gg = dict(self.g)
                for c in C:
                    gg[c] = free[c]
                self.consider(gg, set(C), None, "phase1-free")
                continue
            common = set(required[0][1])
            for _, hs in required[1:]:
                common &= hs
            if not common:
                continue
            for h in sorted(common):
                if time.process_time() > self.deadline:
                    self.stop = True
                    return
                if not self.allowed_h(h):
                    continue
                # h itself must be one-step derivable from B
                dh = can_derive(h, B, self.L)
                if dh is None:
                    continue
                gg = dict(self.g)
                gg[h] = dh
                ok = True
                for c in C:
                    if c in free:
                        gg[c] = free[c]
                    else:
                        rec = None
                        for b in B:
                            rec = derive(h, b, c, self.L) or derive(b, h, c, self.L)
                            if rec is not None:
                                break
                        if rec is None:
                            rec = derive(h, h, c, self.L)
                        if rec is None:
                            ok = False
                            break
                        gg[c] = rec
                if not ok:
                    continue
                self.consider(gg, set(C), h, "phase1-hub")

    # -- phase 2: single-value one-new-h last step --------------------------
    def phase2(self):
        U = self.S | self.starts
        db = one_step_map(U, self.L)
        for v in sorted(self.S):
            if self.stop:
                return
            B = (self.S - {v}) | self.starts
            recs = {}
            for b in B:
                for h in inverse_candidates(v, b, self.L):
                    if h not in db or h in recs:
                        continue
                    d = derive(h, b, v, self.L) or derive(b, h, v, self.L)
                    if d is not None:
                        recs[h] = d
            for h, rec in recs.items():
                if time.process_time() > self.deadline:
                    self.stop = True
                    return
                if not self.allowed_h(h):
                    continue
                gg = dict(self.g)
                gg[h] = db[h]
                gg[v] = rec
                self.consider(gg, {v}, h, "phase2-single")
            # self-operand h op h = v
            for h in sorted(B):
                if time.process_time() > self.deadline:
                    self.stop = True
                    return
                if not self.allowed_h(h):
                    continue
                d = derive(h, h, v, self.L)
                if d is not None:
                    gg = dict(self.g)
                    gg[h] = db.get(h)
                    if gg[h] is None:
                        continue
                    gg[v] = d
                    self.consider(gg, {v}, h, "phase2-self")

    def run(self):
        t0 = time.process_time()
        self.phase1()
        self.phase2()
        return {
            "allow_new": self.allow_new,
            "evaluated": self.evaluated,
            "size_wins": self.size_wins,
            "schedule_fails": self.schedule_fails,
            "replay_fails": self.replay_fails,
            "accepted": len(self.rewrites),
            "old_length": self.n,
            "new_length": len(self.best),
            "saved": self.n - len(self.best) if self.best != self.program else 0,
            "cpu_seconds": round(time.process_time() - t0, 6),
            "rewrites": self.rewrites,
            "best": self.best,
        }


def run_search(q, program, donor_program, allow_new, budget_seconds):
    """Run one arm for one puzzle inside a process_time deadline."""
    t0 = time.process_time()
    s = Search(q, program, donor_program, allow_new, t0 + budget_seconds)
    out = s.run()
    out["cpu_seconds"] = round(time.process_time() - t0, 6)
    out["budget_seconds"] = budget_seconds
    return out


if __name__ == "__main__":
    print(json.dumps({"note": "library module; see run.py and README.md"}))
