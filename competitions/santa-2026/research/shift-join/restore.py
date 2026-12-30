"""Rebuild the four winning programs from arithmetic and a topological order only."""
import argparse
import hashlib
import json
from pathlib import Path

from probe import (F, ROOT, answer, apply_steps, compact, dual, read, replay,
                   require, select, sha, unpack, write)

EVIDENCE = ROOT / "docs/reports/shift-join"


def allocate_fixed(q, graph, order, stack):
    """Assign slots by last use. Match the two original compilers' tie rules."""
    require(sorted(order) == list(range(len(graph))), "invalid permutation")
    keys = list(graph)
    seq = [keys[j] for j in order]
    last = {x: j for j, v in enumerate(seq) for x in graph[v][1:]}
    live = {v: j for j, v in enumerate(q[0]) if v in last}
    free = sorted(set(range(q[3])) - set(live.values()), reverse=True)
    program = []
    peak = len(live)
    for j, v in enumerate(seq):
        op, x, y = graph[v]
        a, b = live[x], live[y]
        for u in dict.fromkeys((x, y)):
            if last[u] == j:
                free.append(live.pop(u))
        require(free, "register pressure")
        peak = max(peak, len(live)+1)
        if not stack:
            free.sort(reverse=True)
        dst = free.pop()
        program.append([op, a, b, dst])
        if v in last:
            live[v] = dst
        else:
            free.append(dst)
    return program, peak


def reconstruct(rows, base):
    orders = json.loads((EVIDENCE/"orders.json").read_text())
    records = json.loads((EVIDENCE/"ledger.json").read_text())
    updates = {}
    audit = {}
    for rec in records:
        j = rec["B"]["join"]
        if "chosen" not in j:
            continue
        i = rec["id"]
        row, old = rows[i], base[i]
        t, cut = select(row, old)
        q = unpack(row)
        w = j["candidates"][j["chosen"]]
        h, _ = apply_steps(q, old, t, cut, w)
        new, peak = allocate_fixed(q, h, orders[i], w["schedule"] == "regc_stage3")
        replay(row, new)
        require(len(new) < len(old), "not shorter")
        digest = hashlib.sha256(compact(new).encode()).hexdigest()
        require(digest == rec["hashes"]["pure"], "rebuilt program differs")
        updates[i] = new
        audit[i] = dict(old=len(old), new=len(new), peak=peak, program_sha256=digest)
    require(set(updates) == set(orders) and len(updates) == 4, "incomplete evidence")
    return updates, audit


def main():
    ap = argparse.ArgumentParser()
    for arg in ("puzzles", "source", "output"):
        ap.add_argument(arg, type=Path)
    a = ap.parse_args()
    require(sha(a.puzzles) == F["puzzles"] and sha(a.source) == F["input"], "input hash")
    require(not a.output.exists() and (ROOT/"submissions") not in a.output.resolve().parents,
            "use a fresh private output path")
    rows = read(a.puzzles)
    records = read(a.source)
    base = {i: json.loads(r["program"]) for i, r in records.items()}
    changes, audit = reconstruct(rows, base)
    for i, p in changes.items():
        records[i] = answer(i, p)
    write(a.output, list(records.values()))
    original = a.source.read_bytes().splitlines(keepends=True)
    revised = a.output.read_bytes().splitlines(keepends=True)
    require(len(original) == len(revised) == 1001 and original[0] == revised[0], "file format")
    require({i for i, x, y in zip(records, original[1:], revised[1:]) if x != y} == set(changes),
            "unexpected byte differences")
    proof = dual(a.puzzles, a.output)
    require(proof["python"]["score"] == 131585 and proof["python"]["validated"] == 1000,
            "candidate verification")
    print(json.dumps(dict(input_sha256=sha(a.source), changed=audit, unchanged=996,
                          **proof), indent=2))


if __name__ == "__main__":
    main()
