"""Frozen terminal-cone arithmetic probe. No score file or pointer updates."""
import argparse
import concurrent.futures
import csv
import ctypes as C
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tempfile
import time
from collections import Counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from algorithms.common import arithmetic, replay, unpack
from algorithms.cone_graph import graph, schedule, reachable
from algorithms.raw_v18 import stratum

F = json.loads((HERE / "protocol.json").read_text())
V21 = ROOT / "experiments/v21-tools/v21_triwalk_pro"
LIB = V21.with_name("libreg_compiler.so")
EXE = ROOT / "experiments/shift-join/join"
PY = ROOT / "src/verify.py"
JS = ROOT / "research/joint-search/replay.cjs"
LABELS = ("input", "A", "pure", "B")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compact(obj):
    return json.dumps(obj, separators=(",", ":"))


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def read(path):
    with open(path, newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_id = {r["id"]: r for r in rows}
    require(len(rows) == len(by_id), "duplicate id")
    return by_id


def write(path, rows):
    with path.open("x", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def answer(pid, program):
    return {"id": pid, "program": compact(program)}


def cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + r.ru_utime + r.ru_stime


def select(row, base):
    """Delete only terminal target t; count what the other targets no longer need."""
    q = unpack(row)
    g, _ = graph(q, base)
    require(len(g) == len(base), "nonunique outputs")
    needed = Counter(u for _, a, b in g.values() for u in {a, b})
    goals = set(q[1])
    cuts = {}
    for t in goals.intersection(g):
        if needed[t]:
            continue
        counts = needed.copy()
        todo = [t]
        cut = set()
        while todo:
            v = todo.pop()
            cut.add(v)
            for u in set(g[v][1:]):
                counts[u] -= 1
                if not counts[u] and u in g and u not in goals:
                    todo.append(u)
        cuts[t] = cut
    t = min(cuts, key=lambda x: (-len(cuts[x]), x), default=None)
    return t, cuts.get(t, set())


def inputs(puzzles, source):
    require(sha(puzzles) == F["puzzles"] and sha(source) == F["input"], "wrong input")
    rows, files = read(puzzles), read(source)
    require(len(rows) == 1000 and set(rows) == set(files), "coverage")
    base = {i: json.loads(r["program"]) for i, r in files.items()}
    require(sum(map(len, base.values())) == 131589, "wrong input score")
    groups = {}
    for i in rows:  # only dependency counts; no arithmetic candidate generation
        t, cut = select(rows[i], base[i])
        groups.setdefault((stratum(rows[i]), len(cut)), []).append((t, i))
    cohort = groups["independent", 8] + sorted(groups["bands", 8])[:3]
    require(len(cohort) == 8 and {i for _, i in cohort} == set(F["ids"]), "cohort drift")
    return rows, base, {f"{k}/{n}": len(g) for (k, n), g in sorted(groups.items())}


def apply_steps(q, base, t, cut, witness):
    """Recheck arithmetic, including the sign, before attempting allocation."""
    g, rank = graph(q, base)
    h = {z: r for z, r in g.items() if z not in cut}
    known = set(h).union(q[0])
    steps = witness["steps"]
    require(0 < len(steps) < len(cut) and steps[-1][3] == t, "wrong terminal or cost")
    require(steps[-2] == ["*", witness["d"], witness["q"], witness["product"]]
            and witness["r"] in steps[-1][1:3], "wrong product witness")
    for op, a, b, z in steps:
        require(a in known and b in known and 0 < z <= q[2], "unavailable operand/range")
        require(arithmetic(op, a, b) == z, "wrong arithmetic")
        if z not in known:
            h[z] = (op, a, b)
            known.add(z)
    require(len(h) < len(g), "no saving")
    live = reachable(q, h)
    require(live is not None, "cyclic or incomplete rewrite")
    keep = set(live)
    return {v: r for v, r in h.items() if v in keep}, rank


def allocate(q, h, rank):
    # Try the existing simple scheduler, then v21's compiler on these fixed
    # recipes (stage 3, no rematerialization and no arithmetic search).
    result = schedule(q, h, rank)
    if result is not None:
        return result, "cone_graph"
    I, Long, D = C.c_int, C.c_int64, C.c_double
    class Opt(C.Structure):
        _fields_ = list(zip("regs stage beam penalty minimize trap remat max_remat restarts".split(),
                           [I, I, I, D, I, I, I, I, I]))
    class Report(C.Structure):
        _fields_ = list(zip("valid length nodes peak steps mean f r lower remat stage ms".split(),
                           [I, I, I, I, I, D, I, I, I, I, I, D]))
    s, targets, limit, regs = q
    n = len(h)
    index = {v: j for j, v in enumerate(s + list(h))}
    left = (I*n)(*(index[x] for _, x, y in h.values()))
    right = (I*n)(*(index[y] for _, x, y in h.values()))
    ops = "".join(r[0] for r in h.values()).encode()
    options = Opt(regs, 3, 256, 0.01, 1, 0, 0, 0, 24)
    report = Report()
    out = (C.c_char*n)()
    a, b, d = [(I*n)() for _ in range(3)]
    rc = C.CDLL(str(LIB)).regc_compile_dag(
        len(s), (Long*len(s))(*s), len(targets), (Long*len(targets))(*targets),
        Long(limit), n, (Long*n)(*h), ops, left, right, (I*n)(*range(n)),
        C.byref(options), n, out, a, b, d, None, C.byref(report))
    if rc or not report.valid or report.length != n:
        return None, "infeasible_or_not_found"
    return [[out[j].decode(), a[j], b[j], d[j]] for j in range(n)], "regc_stage3"


def child(cmd, remaining, data=None):
    def limit():
        n = math.ceil(remaining)
        resource.setrlimit(resource.RLIMIT_CPU, (n, n))
    require(remaining > 0, "arm over budget")
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", LD_LIBRARY_PATH=str(LIB.parent))
    p = subprocess.run(cmd, input=data, text=True, capture_output=True, timeout=600,
                       preexec_fn=limit, env=env)
    if p.returncode:
        raise RuntimeError(f"{cmd[0]} returned {p.returncode}: {p.stderr[-800:]}")
    return p


def rewrite(row, base, remaining):
    q = unpack(row)
    t, cut = select(row, base)
    g, _ = graph(q, base)
    paid = sorted((set(g) - cut).union(q[0]))
    data = " ".join(map(str, [t, q[2], len(cut)-1, len(paid), *paid])) + "\n"
    p = child([EXE, str(F["join_cpu_s"])], remaining(), data)
    stats = json.loads(p.stderr)
    stats.update(target=t, paid=len(paid), old=[[op, a, b, z] for z, (op, a, b)
                                                in g.items() if z in cut], candidates=[])
    best = base
    for line in p.stdout.splitlines():
        w = json.loads(line)
        h, rank = apply_steps(q, base, t, cut, w)
        stats["candidates"].append(w)
        if len(h) >= len(best) or remaining() < 3:
            w["schedule"] = "skipped_after_win_or_budget"
            continue
        result, w["schedule"] = allocate(q, h, rank)
        if result is not None:
            replay(row, result)
            require(len(result) == len(h), "schedule modified graph size")
            if len(result) < len(best):
                best = result
                stats["chosen"] = len(stats["candidates"])-1
    require(len(stats["candidates"]) == stats["hits"], "witness count")
    return best, stats


def trial(row, base, arm, folder):
    pid = row["id"]
    start = cpu()
    remaining = lambda: F["hard_cpu_s"] - (cpu() - start)
    pure, detail = base, None
    if arm == "B":
        pure, detail = rewrite(row, base, remaining)
    join_time = cpu()-start if arm == "B" else 0
    write(folder/"p.csv", [row])
    write(folder/"in.csv", [answer(pid, pure)])
    allotment = F["target_cpu_s"] - (cpu()-start)
    prog, log = pure, []
    before = cpu()
    if allotment >= 0.1:
        p = child([V21, "--puzzles", folder/"p.csv", "--in-csv", folder/"in.csv",
                   "--out-csv", folder/"out.csv", "--time", str(allotment), "--cpu",
                   "--multi-temp", "--seed", str(F["seed"]), "--threads", "1"], remaining())
        log = [s.strip() for s in p.stderr.splitlines() if pid in s or "SUMMARY]" in s]
        rows = read(folder/"out.csv")
        require(list(rows) == [pid], "control output")
        cand = json.loads(rows[pid]["program"])
        replay(row, cand)
        if len(cand) < len(prog):
            prog = cand
    replay(row, prog)
    end = cpu()
    require(end-start <= F["hard_cpu_s"], "CPU cap exceeded")
    return pure, prog, dict(cpu=end-start, join_cpu=join_time, v21_cpu=end-before,
                            v21_requested=max(0, allotment), v21_log=log, join=detail)


def pair(args):
    j, row, base, dest = args
    pid = row["id"]
    programs = {"input": base}
    order = "BA" if j%2 else "AB"
    ledger = dict(id=pid, stratum=stratum(row), order=order)
    for arm in order:
        with tempfile.TemporaryDirectory() as temp:
            pure, programs[arm], ledger[arm] = trial(row, base, arm, Path(temp))
        if arm == "B":
            programs["pure"] = pure
        print(pid, arm, len(base), len(pure), len(programs[arm]), round(ledger[arm]["cpu"], 3), flush=True)
        save(dest/f"{pid}-{arm}.json", dict(log=ledger[arm], pure=pure, program=programs[arm]))
    ledger["hashes"] = {k: hashlib.sha256(compact(v).encode()).hexdigest() for k, v in programs.items()}
    return ledger, programs


def dual(qs, sub):
    def run(cmd):
        return json.loads(subprocess.check_output([*cmd, qs, sub], text=True))
    py = run([sys.executable, PY])
    js = run(["node", JS])
    require(py["puzzles"] == py["validated"] and all(js[k] == v for k, v in py.items()),
            "dual replay mismatch")
    return {"python": py, "bigint": js}


def verify(rows, base, dest):
    ids = F["ids"]
    records = json.loads((dest/"ledger.json").read_text())
    require([r["id"] for r in records] == ids, "ledger ids")
    programs = {}
    receipts = {}
    results = []
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        write(tmp/"subset.csv", [rows[i] for i in ids])
        for label in LABELS:
            path = dest/f"{label}.csv"
            sub = read(path)
            require(list(sub) == ids, "output ids")
            programs[label] = {i: json.loads(r["program"]) for i, r in sub.items()}
            receipts[label] = dual(tmp/"subset.csv", path)
        for r in records:
            i = r["id"]
            x = {key: val[i] for key, val in programs.items()}
            require(x["input"] == base[i], "input program changed")
            require(len(x["A"]) <= len(base[i]) and len(x["B"]) <= len(x["pure"])
                    <= len(base[i]), "nonmonotone arm")
            detail = r["B"]["join"]
            t, cut = select(rows[i], base[i])
            require(t == detail["target"] and {v[3] for v in detail["old"]} == cut, "wrong cut")
            if "chosen" in detail:
                witness = detail["candidates"][detail["chosen"]]
                q = unpack(rows[i])
                h, _ = apply_steps(q, base[i], t, cut, witness)
                require(graph(q, x["pure"])[0] == h, "pure program changed retained recipes")
            else:
                require(x["pure"] == base[i], "unattributed arithmetic")
            write(tmp/f"{i}.csv", [rows[i]])
            receipts[i] = {}
            for label, program in x.items():
                require(hashlib.sha256(compact(program).encode()).hexdigest() == r["hashes"][label],
                        "program hash")
                sub = tmp/f"{i}-{label}.csv"
                write(sub, [answer(i, program)])
                receipts[i][label] = dual(tmp/f"{i}.csv", sub)
            h, a, p, b = (len(x[k]) for k in LABELS)
            results.append(dict(id=i, stratum=r["stratum"], H=h, A=a, pure=p, B=b,
                                A_saved=h-a, pure_saved=h-p, B_v21=p-b, B_saved=h-b,
                                extra_pure=max(a-p, 0), overlap_steps=h-max(a,p), A_minus_B=a-b,
                                cpu_A=r["A"]["cpu"], cpu_pure=round(r["B"]["join_cpu"],6),
                                cpu_B=r["B"]["cpu"]))
    return results, receipts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("puzzles", type=Path)
    ap.add_argument("input", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    out = args.out
    rows, base, profile = inputs(args.puzzles, args.input)
    full = dual(args.puzzles, args.input)
    require(full["python"]["score"] == 131589, "baseline score")
    if args.verify:
        results, receipts = verify(rows, base, out)
        require(receipts == json.loads((out/"replay.json").read_text()), "receipt drift")
        require(results == json.loads((out/"paired.json").read_text()), "score drift")
        print("OK: 1000 baseline rows, 4 subsets, 32 single-row pairs, arithmetic and scores")
        return
    out.mkdir(parents=True)
    ids = F["ids"]
    for label, report in full.items():
        save(out/f"full.{label}.json", report)
    files = [HERE/"protocol.json", HERE/"probe.py", HERE/"join.cpp", EXE, V21, LIB,
             ROOT/"research/v21/v21_triwalk_pro.cpp", ROOT/"research/v21/reg_compiler.cpp",
             PY, JS, ROOT/"src/simulator.html"]
    save(out/"metadata.json", dict(profile=profile, jobs=4, platform=platform.platform(),
         python=platform.python_version(), node=subprocess.check_output(["node", "-v"], text=True).strip(),
         compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
         sha256={str(f.relative_to(ROOT)): sha(f) for f in files}))
    scratch = out.parent/(out.name+"-logs")
    scratch.mkdir()
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        data = list(pool.map(pair, [(j, rows[i], base[i], scratch) for j, i in enumerate(ids)]))
    save(out/"ledger.json", [d[0] for d in data])
    for label in LABELS:
        write(out/f"{label}.csv", [answer(i, d[1][label]) for i, d in zip(ids, data)])
    results, receipts = verify(rows, base, out)
    save(out/"replay.json", receipts)
    save(out/"paired.json", results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
