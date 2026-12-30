#!/usr/bin/env python3
"""v55 two-parent DAG splice: replace A's exclusive target cones by B's smaller subtrees, then anneal.

A = incumbent (per-puzzle shortest). B = another legal program of the same puzzle (F-line / from-scratch).
For each target t with exclusive cone exclA(t) in A, coneB(t) in B: candidate saving
    |exclA(t)| - |coneB(t) \\ nodesA|.
Greedy: add targets in decreasing saving while the spliced recipe map stays acyclic, complete and
schedulable without spills (cone_graph.schedule). The result is a legal *starting* program for v21.
Then run v21 for --time seconds on the splice and keep only programs strictly shorter than A.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from algorithms import cone_graph as cg  # noqa: E402

HERE = Path(__file__).resolve().parent
PUZZLES = ROOT / "data/puzzles.csv"
BINARY = ROOT / "experiments/v21-tools/v21_triwalk_pro"
VARIANTS = ROOT / "experiments/v48-variants/variants.jsonl"
PARENTS = [ROOT / f"experiments/v18-src/v17f/{n}.csv" for n in ("r04", "r09", "r14", "r17", "r19", "r21", "r25", "r27")] + [ROOT / "experiments/v19-full/v19.csv"]


def read_sub(path):
    return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(path, newline=""))}


def closure(g, roots, startset):
    seen = set()
    st = [v for v in roots if v not in startset]
    while st:
        v = st.pop()
        if v in seen:
            continue
        seen.add(v)
        _, x, y = g[v]
        if x not in startset:
            st.append(x)
        if y not in startset:
            st.append(y)
    return seen


def splice(q, pA, pB):
    """Return list of (saving, program) splices, best first (may be empty)."""
    gA, orderA = cg.graph(q, pA)
    gB, _ = cg.graph(q, pB)
    startset = set(q[0])
    tg = [t for t in q[1] if t not in startset]
    conesA = {t: closure(gA, [t], startset) for t in tg}
    useA = {}
    for t in tg:
        for v in conesA[t]:
            useA[v] = useA.get(v, 0) + 1
    nodesA = set(useA)
    exclA = {t: {v for v in conesA[t] if useA[v] == 1} for t in tg}
    conesB = {t: closure(gB, [t], startset) for t in tg}
    cand = []
    for t in tg:
        new = conesB[t] - nodesA
        save = len(exclA[t] - conesB[t]) - len(new)
        if save > 0:
            cand.append((save, t, new))
    cand.sort(key=lambda c: (-c[0], c[1]))
    results = []
    chosen = []
    g = dict(gA)
    cur = len(pA)
    for save, t, new in cand:
        # keep every A recipe; only re-target t to B's recipe and add B's new cone nodes.
        # Nodes of A that become unreachable are dropped automatically by reachable().
        g2 = dict(g)
        for v in conesB[t]:  # whole B path with B's recipes (closed under B)
            g2[v] = gB[v]
        new = conesB[t] - nodesA
        topo = cg.reachable(q, g2)
        if topo is None:
            continue
        order = dict(orderA)
        for v in new:
            order.setdefault(v, 10 ** 8)
        prog = cg.schedule(q, g2, order, topo)
        if prog is None or len(prog) >= cur:
            continue
        g = g2
        cur = len(prog)
        chosen.append(t)
        results.append((len(pA) - len(prog), prog, len(chosen)))
    return results  # each strictly shorter than A already


def run_v21(rows_env, pid, prog, t, seed, outdir, tag):
    idsf, outf, logf = outdir / f"{pid}-{tag}.ids", outdir / f"{pid}-{tag}.csv", outdir / f"{pid}-{tag}.log"
    idsf.write_text(pid + "\n")
    in_csv = outdir / f"{pid}-{tag}-in.csv"
    with open(in_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        w.writerow([pid, json.dumps(prog, separators=(",", ":"))])
    env = dict(os.environ)
    env["DYLD_LIBRARY_PATH"] = str(BINARY.parent) + ":" + env.get("DYLD_LIBRARY_PATH", "")
    env["OMP_NUM_THREADS"] = "1"
    cmd = [str(BINARY), "--puzzles", str(PUZZLES), "--in-csv", str(in_csv), "--ids-file", str(idsf),
           "--out-csv", str(outf), "--time", str(t), "--seed", str(seed), "--threads", "1", "--cpu", "--multi-temp",
           "--variants-jsonl", str(VARIANTS)]
    with logf.open("w") as log:
        r = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=t * 4 + 300)
    if r.returncode or not outf.exists():
        return None
    best = None
    for row in csv.DictReader(open(outf, newline="")):
        p = json.loads(row["program"])
        try:
            cg.replay(rows_env[pid], p)
        except Exception:
            continue
        if best is None or len(p) < len(best):
            best = p
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "experiments/v53-time-scaling/out.csv"))
    ap.add_argument("--outdir", default=str(ROOT / "experiments/v55-splice-dev"))
    ap.add_argument("--ids", default=None, help="file with puzzle ids (dev); default = freeze below")
    ap.add_argument("--freeze-dev", action="store_true")
    ap.add_argument("--time", type=float, default=10.0)
    ap.add_argument("--seed", type=int, default=20261264)
    ap.add_argument("--max-splices", type=int, default=2, help="anneal at most this many splices per puzzle")
    ap.add_argument("--jobs", type=int, default=10)
    a = ap.parse_args()
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "runs").mkdir(exist_ok=True)
    rows = {r["id"]: r for r in csv.DictReader(open(PUZZLES, newline=""))}
    q = {pid: (json.loads(r["starting_values"]), json.loads(r["targets"]), int(r["value_limit"]), int(r["registers"]))
         for pid, r in rows.items()}
    base = read_sub(a.input)
    if a.freeze_dev:
        rng = random.Random(20261265)
        order = sorted(base, key=lambda p: (-len(base[p]), p))
        dev = order[:20] + sorted(rng.sample(order[20:], 20))
        (HERE / "dev.json").write_text(json.dumps(dict(rule="top-20 by L + 20 seeded random from rest", ids=dev), indent=2) + "\n")
        ids = dev
    else:
        ids = [l.strip() for l in open(a.ids) if l.strip()] if a.ids else json.load(open(HERE / "dev.json"))["ids"]
    parents = {str(p.relative_to(ROOT)): read_sub(p) for p in PARENTS if p.exists()}
    print("parents:", {k: sum(len(v) for v in d.values()) for k, d in parents.items()}, file=sys.stderr)

    # 1. splices
    t0 = time.time()
    tasks = []
    table = []
    for pid in ids:
        pA = base[pid]
        rec = dict(id=pid, L=len(pA), splices=0, best_splice=None, from_parent=None)
        allsp = []
        for name, d in parents.items():
            pB = d.get(pid)
            if pB is None or pB == pA:
                continue
            for save, prog, k in splice(q[pid], pA, pB):
                allsp.append((len(prog), name, prog))
        allsp.sort(key=lambda s: (s[0], s[1]))
        rec["splices"] = len(allsp)
        for i, (ln, name, prog) in enumerate(allsp[: a.max_splices]):
            tasks.append((pid, i, ln, name, prog))
        if allsp:
            rec["best_splice"] = allsp[0][0]
            rec["from_parent"] = allsp[0][1]
        table.append(rec)
    print(f"splice phase {time.time()-t0:.1f}s; puzzles with >=1 strictly shorter splice: "
          f"{sum(1 for r in table if r['splices'])}/{len(table)}; direct saved: "
          f"{sum(r['L']-r['best_splice'] for r in table if r['splices'])}", file=sys.stderr)
    json.dump(table, open(out / "splice_table.json", "w"), indent=1)

    # 2. anneal splices
    def one(task):
        pid, i, ln, name, prog = task
        best = run_v21(q, pid, prog, a.time, a.seed + i, out / "runs", f"s{i}")
        return dict(id=pid, idx=i, splice_len=ln, parent=name, annealed=(len(best) if best else None), prog=best)

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        ann = list(ex.map(one, tasks))
    # 3. merge: best per puzzle among splice-direct and annealed
    got = {}
    src = {}
    for pid, i, ln, name, prog in tasks:
        if ln < len(got.get(pid, base[pid])):
            got[pid], src[pid] = prog, f"splice:{name}"
    for r in ann:
        if r["annealed"] is not None and r["annealed"] < len(got.get(r["id"], base[r["id"]])):
            got[r["id"]], src[r["id"]] = r["prog"], f"anneal:{r['parent']}#{r['idx']}"
    improved = [dict(id=pid, L=len(base[pid]), new=len(got[pid]), saved=len(base[pid]) - len(got[pid]), source=src[pid]) for pid in ids if pid in got]
    merged = {pid: got.get(pid, base[pid]) for pid in ids}
    for pid, p in merged.items():
        cg.replay(q[pid], p)
    with open(out / "out.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in ids:
            w.writerow([pid, json.dumps(merged[pid], separators=(",", ":"))])
    summary = dict(input=a.input, ids=len(ids), input_score=sum(len(base[p]) for p in ids),
                   output_score=sum(len(p) for p in merged.values()),
                   improved=improved, saved=sum(r["saved"] for r in improved),
                   splices=len(tasks), wall_seconds=round(time.time() - t0, 1))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "improved"}, indent=2))
    for r in improved:
        print(r)


if __name__ == "__main__":
    main()
