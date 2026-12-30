#!/usr/bin/env python3
"""Build an expanded value-set variant pool for v21 ``--variants-jsonl``.

Scan every archived ``id,program`` CSV under experiments/, docs/ and research/
(``experiments/v23-next`` is excluded: it is the live v23 work area, not an
archived input).  For each legal program replay it exactly like v21's
``replayValueSet`` and record the distinct non-start values it produces, in
first-occurrence order.  Sets are deduplicated per puzzle (key = sorted tuple),
filtered by size relative to the current candidate's value-set cost and capped
per puzzle with a deterministic diversity-aware selection.

The output ``variants.jsonl`` uses the ``{"id": ..., "values": [...]}`` schema
accepted by v21 ``loadVariantsJsonl`` (values are the full non-start value set;
start values are added by the binary itself).

This script only reads archived inputs and writes under the paths given on the
command line (default: experiments/v23-next/variants).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PUZZLES = ROOT / "data/puzzles.csv"
DEFAULT_BASE = ROOT / "experiments/v22-roadmap/merged-v22-best-131503.csv"
DEFAULT_OUTDIR = ROOT / "experiments/v23-next/variants"
DEFAULT_LEGACY = [ROOT / "experiments/v18-src/variants/history-variants.jsonl"]
SCAN_ROOTS = ("experiments", "docs", "research")
# Live v23 work area: excluded from the archive scan (not an archived input).
EXCLUDE_PREFIXES = ("experiments/v23-next", "research/v23-next", "docs/reports/v23-next")


def load_puzzles(path=PUZZLES):
    puzzles = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            puzzles[r["id"]] = (
                json.loads(r["starting_values"]),
                json.loads(r["targets"]),
                int(r["value_limit"]),
                int(r["registers"]),
            )
    return puzzles


def replay_values(q, prog):
    """Exact Python mirror of v21 ``replayValueSet``.

    Returns the distinct values produced by instructions that are not already
    present among the starting values, in first-occurrence order.  Raises
    ``ValueError`` on any illegal instruction, operand, result or uncovered
    target -- exactly the legality rules used by v21 ``eval_op_exact``.
    """
    start, targets, L, R = q
    regs = list(start) + [0] * (R - len(start))
    init = [True] * len(start) + [False] * (R - len(start))
    seen = set(start)
    vals = []
    for ins in prog:
        if type(ins) is not list or len(ins) != 4:
            raise ValueError("instruction shape")
        op, a, b, d = ins
        if type(op) is not str or len(op) != 1 or op not in "+-*/":
            raise ValueError("operator")
        if type(a) is not int or type(b) is not int or type(d) is not int:
            raise ValueError("register type")
        if not (0 <= a < R and 0 <= b < R and 0 <= d < R):
            raise ValueError("register range")
        if not (init[a] and init[b]):
            raise ValueError("uninitialized")
        x, y = regs[a], regs[b]
        if x == 0 or y == 0 or x > L or y > L:
            raise ValueError("operand range")
        if op == "+":
            if x > L - y:
                raise ValueError("result range")
            z = x + y
        elif op == "-":
            if x <= y:
                raise ValueError("result range")
            z = x - y
        elif op == "*":
            if x > L // y:
                raise ValueError("result range")
            z = x * y
        else:
            if y == 0 or x % y:
                raise ValueError("division")
            z = x // y
        if z < 1 or z > L:
            raise ValueError("result range")
        regs[d] = z
        init[d] = True
        if z not in seen:
            seen.add(z)
            vals.append(z)
    if not set(targets) <= seen:
        raise ValueError("targets")
    return vals


def jaccard(a, b):
    """Jaccard similarity of two value sets given as Python sets."""
    inter = len(a & b)
    union = len(a) + len(b) - inter
    return (inter / union) if union else 1.0


def read_base(path, puzzles):
    rows = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            pid = r["id"]
            prog = json.loads(r["program"])
            vals = replay_values(puzzles[pid], prog)
            rows[pid] = dict(prog_len=len(prog), values=vals, set=set(vals))
    if set(rows) != set(puzzles):
        raise SystemExit("base CSV ids do not match puzzles")
    return rows


def sha256_file(path, bufsize=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(bufsize)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def find_program_files(roots=SCAN_ROOTS, exclude=EXCLUDE_PREFIXES):
    files = []
    for root in roots:
        for p in (ROOT / root).rglob("*.csv"):
            rel = p.relative_to(ROOT).as_posix()
            if any(rel == e or rel.startswith(e + "/") for e in exclude):
                continue
            try:
                with open(p, newline="") as fh:
                    hdr = next(csv.reader(fh), None)
            except Exception:
                continue
            if hdr and "id" in hdr and "program" in hdr:
                files.append(p)
    return sorted(files)


def scan_archive(puzzles, files, base):
    """Replay every archived program and dedupe value sets per puzzle.

    Returns (per_puzzle, manifest, totals).
    """
    # per puzzle: key -> record
    per = {pid: {} for pid in puzzles}
    manifest = []
    totals = defaultdict(int)
    t0 = time.time()
    for i, path in enumerate(files):
        rel = path.relative_to(ROOT).as_posix()
        st = path.stat()
        m = dict(path=rel, bytes=st.st_size, mtime=st.st_mtime,
                 sha256=sha256_file(path), rows=0, parsed=0, replayed=0,
                 parse_errors=0, replay_errors=0, unknown_ids=0,
                 new_sets=0, dup_sets=0)
        try:
            fh = open(path, newline="")
            rd = csv.DictReader(fh)
        except Exception:
            manifest.append(m)
            continue
        with fh:
            for r in rd:
                m["rows"] += 1
                totals["rows"] += 1
                pid = (r.get("id") or "").strip()
                if pid not in puzzles:
                    m["unknown_ids"] += 1
                    totals["unknown_ids"] += 1
                    continue
                try:
                    prog = json.loads(r.get("program") or "")
                except Exception:
                    m["parse_errors"] += 1
                    totals["parse_errors"] += 1
                    continue
                if (type(prog) is not list or len(prog) == 0 or len(prog) > 4096
                        or any(type(x) is not list or len(x) != 4 for x in prog)):
                    m["parse_errors"] += 1
                    totals["parse_errors"] += 1
                    continue
                m["parsed"] += 1
                totals["parsed"] += 1
                try:
                    vals = replay_values(puzzles[pid], prog)
                except Exception:
                    m["replay_errors"] += 1
                    totals["replay_errors"] += 1
                    continue
                m["replayed"] += 1
                totals["replayed"] += 1
                totals["ops"] += len(prog)
                key = tuple(sorted(vals))
                if not key:
                    m["replay_errors"] += 1
                    totals["replay_errors"] += 1
                    continue
                cur = per[pid].get(key)
                if cur is None:
                    per[pid][key] = dict(values=vals, size=len(vals),
                                         min_prog_len=len(prog),
                                         count=1, first_source=rel)
                    m["new_sets"] += 1
                else:
                    cur["count"] += 1
                    m["dup_sets"] += 1
                    if len(prog) < cur["min_prog_len"]:
                        cur["min_prog_len"] = len(prog)
                        cur["values"] = vals
            totals["files"] += 1
        manifest.append(m)
    totals["scan_seconds"] = round(time.time() - t0, 2)
    return per, manifest, totals


def select_for_puzzle(entries, base_set, base_cost, cap, close_slots, close_margin):
    """Deterministic diversity-aware selection of at most ``cap`` sets.

    * entries: list of candidate records (with ``size``, ``values``, ``key``).
    * All candidates already satisfy size <= base_cost + margin and != base set.
    * Stage 1 keeps up to ``close_slots`` sets with size <= base_cost +
      ``close_margin``; stage 2 fills the rest.  Each stage uses greedy
      farthest-point sampling on Jaccard similarity (seeded with the base set),
      ties broken by smaller set, shorter source program and a hash of the key.
    """
    if cap <= 0 or len(entries) <= cap:
        return list(entries), dict(close=sum(1 for e in entries if e["size"] <= base_cost + close_margin))

    def key_hash(e):
        return hashlib.sha1(repr(e["key"]).encode()).hexdigest()

    selected = []
    selected_keys = set()
    chosen_sets = [base_set]
    considered = []

    def pick_from(pool, n):
        nonlocal considered
        for _ in range(n):
            best = None
            for e in pool:
                if e["key"] in selected_keys:
                    continue
                es = e["set"]
                mind = min(1.0 - jaccard(es, s) for s in chosen_sets)
                score = (mind, -e["size"], -e["min_prog_len"], key_hash(e))
                if best is None or score > best[0]:
                    best = (score, e)
            if best is None:
                break
            e = best[1]
            selected.append(e)
            selected_keys.add(e["key"])
            chosen_sets.append(e["set"])
            considered.append(e["key"])

    close = [e for e in entries if e["size"] <= base_cost + close_margin]
    rest = [e for e in entries if e["size"] > base_cost + close_margin]
    pick_from(close, min(close_slots, cap))
    n_close = len(selected)
    need = cap - len(selected)
    if need > 0:
        pick_from(rest, need)
    # If one bucket ran out, fill from the other (still greedy).
    need = cap - len(selected)
    if need > 0:
        leftover = [e for e in entries if e["key"] not in selected_keys]
        pick_from(leftover, need)
    # canonical output order: size ascending, then hash, for readability/determinism
    selected.sort(key=lambda e: (e["size"], key_hash(e)))
    return selected, dict(close=n_close)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(DEFAULT_BASE))
    ap.add_argument("--outdir", default=str(DEFAULT_OUTDIR))
    ap.add_argument("--margin", type=int, default=8,
                    help="keep sets with |values| <= base_cost + margin")
    ap.add_argument("--cap", type=int, default=24, help="max variants per puzzle")
    ap.add_argument("--close-slots", type=int, default=12,
                    help="how many of the cap should come from the close bucket")
    ap.add_argument("--close-margin", type=int, default=4,
                    help="close bucket: |values| <= base_cost + close_margin")
    ap.add_argument("--stats-only", action="store_true")
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--legacy-jsonl", action="append", default=None,
                    help="supplemental archived id,program JSONL "
                         "(default: experiments/v18-src/variants/history-variants.jsonl)")
    ap.add_argument("--skip-legacy", action="store_true",
                    help="only use the id,program CSV archive")
    a = ap.parse_args()

    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    puzzles = load_puzzles()
    base = read_base(a.base, puzzles)
    base_costs = {pid: len(v["set"]) for pid, v in base.items()}
    base_lens = {pid: v["prog_len"] for pid, v in base.items()}
    print(f"[base] {a.base}: {len(base)} puzzles, score={sum(base_lens.values())}, "
          f"value-set total={sum(base_costs.values())}", flush=True)

    files = find_program_files()
    print(f"[scan] {len(files)} id,program CSV files; "
          f"{sum(p.stat().st_size for p in files)/1e6:.1f} MB", flush=True)
    per, manifest, totals = scan_archive(puzzles, files, base)
    print(f"[scan] done in {totals['scan_seconds']}s: rows={totals['rows']} "
          f"parsed={totals['parsed']} replayed={totals['replayed']} "
          f"parse_err={totals['parse_errors']} replay_err={totals['replay_errors']} "
          f"unknown={totals['unknown_ids']}", flush=True)

    # ---- supplemental legacy id,program JSONL (not CSV) ----
    csv_only_unique = sum(len(per[pid]) for pid in per)
    legacy_paths = a.legacy_jsonl
    if legacy_paths is None and not a.skip_legacy:
        legacy_paths = [str(p) for p in DEFAULT_LEGACY]
    legacy_manifest = []
    for lp in (legacy_paths or []):
        lp = Path(lp)
        if not lp.is_absolute():
            lp = ROOT / lp
        rel = lp.relative_to(ROOT).as_posix()
        lm = dict(path=rel, bytes=lp.stat().st_size, sha256=sha256_file(lp),
                  records=0, parsed=0, replay_errors=0, unknown_ids=0,
                  new_sets=0, dup_sets=0)
        with open(lp) as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                lm["records"] += 1
                try:
                    o = json.loads(line)
                except Exception:
                    lm["replay_errors"] += 1
                    continue
                pid = o.get("id") or o.get("k")
                if pid not in puzzles:
                    lm["unknown_ids"] += 1
                    continue
                prog = o.get("program")
                if prog is None and "values" in o:
                    vals = [int(v) for v in o["values"]]
                else:
                    try:
                        vals = replay_values(puzzles[pid], prog)
                    except Exception:
                        lm["replay_errors"] += 1
                        continue
                lm["parsed"] += 1
                key = tuple(sorted(vals))
                cur = per[pid].get(key)
                if cur is None:
                    per[pid][key] = dict(values=vals, size=len(vals),
                                         min_prog_len=len(prog) if prog else 0,
                                         count=1, first_source=rel)
                    lm["new_sets"] += 1
                else:
                    cur["count"] += 1
                    lm["dup_sets"] += 1
        legacy_manifest.append(lm)
    totals["legacy_records"] = sum(m["records"] for m in legacy_manifest)
    totals["legacy_new_sets"] = sum(m["new_sets"] for m in legacy_manifest)
    totals["legacy_replay_errors"] = sum(m["replay_errors"] for m in legacy_manifest)

    # ---- raw unique-set statistics (before filtering) ----
    raw_counts = {pid: len(per[pid]) for pid in per}
    size_rel = defaultdict(int)
    diff_hist = defaultdict(int)
    jacc_hist = defaultdict(int)
    eq_nonbase = 0
    eq_nonbase_puzzles = 0
    per_puzzle_rows = []
    for pid in puzzles:
        bset = base[pid]["set"]
        bcost = base_costs[pid]
        entries = list(per[pid].values())
        local_eq_nonbase = 0
        for e in entries:
            e["set"] = set(e["values"])
            e["key"] = tuple(sorted(e["values"]))
            d = e["size"] - bcost
            if d < -2:
                diff_hist["<-2"] += 1
            elif -2 <= d <= 16:
                diff_hist[str(d)] += 1
            else:
                diff_hist[">16"] += 1
            if d < 0:
                size_rel["lt_base"] += 1
            elif d == 0:
                size_rel["eq_base"] += 1
            elif d <= a.close_margin:
                size_rel[f"+1..{a.close_margin}"] += 1
            elif d <= a.margin:
                size_rel[f"+{a.close_margin+1}..{a.margin}"] += 1
            else:
                size_rel[f">+{a.margin}"] += 1
            j = jaccard(bset, e["set"])
            if e["set"] == bset:
                jacc_hist["base_set"] += 1
            elif j >= 0.98:
                jacc_hist[">=0.98"] += 1
            elif j >= 0.90:
                jacc_hist["0.90-0.98"] += 1
            elif j >= 0.70:
                jacc_hist["0.70-0.90"] += 1
            elif j >= 0.25:
                jacc_hist["0.25-0.70"] += 1
            else:
                jacc_hist["<0.25"] += 1
            if d == 0 and e["set"] != bset:
                local_eq_nonbase += 1
        eq_nonbase += local_eq_nonbase
        eq_nonbase_puzzles += 1 if local_eq_nonbase else 0
        per_puzzle_rows.append((pid, base_lens[pid], bcost, len(entries)))

    raw = sorted(raw_counts.values())
    def pct(arr, q):
        return arr[min(len(arr) - 1, int(q * (len(arr) - 1)))] if arr else 0

    raw_summary = dict(
        csv_only_unique_sets=csv_only_unique,
        legacy_added_sets=sum(m["new_sets"] for m in legacy_manifest),
        records_total=sum(raw_counts.values()),
        puzzles_with_sets=sum(1 for v in raw_counts.values() if v),
        per_puzzle_min=raw[0] if raw else 0,
        per_puzzle_median=pct(raw, 0.5),
        per_puzzle_mean=round(sum(raw) / len(raw), 2) if raw else 0,
        per_puzzle_p90=pct(raw, 0.9),
        per_puzzle_max=raw[-1] if raw else 0,
        size_relative_to_base=dict(size_rel),
        diff_histogram=dict(sorted(diff_hist.items(), key=lambda kv: (kv[0] == ">16", kv[0]))),
        equal_size_nonbase=eq_nonbase,
        puzzles_with_equal_size_nonbase=eq_nonbase_puzzles,
        jaccard_to_base=dict(jacc_hist),
    )

    print(json.dumps(raw_summary, indent=2, ensure_ascii=False), flush=True)
    (outdir / "pool_raw_stats.json").write_text(json.dumps(dict(
        base=str(Path(a.base).resolve()),
        totals=dict(totals), raw=raw_summary,
        legacy_sources=legacy_manifest,
    ), indent=2) + "\n")
    (outdir / "files_scanned.csv").write_text(
        "path,bytes,mtime,sha256,rows,parsed,replayed,parse_errors,replay_errors,"
        "unknown_ids,new_sets,dup_sets\n" +
        "".join(
            f'{m["path"]},{m["bytes"]},{m["mtime"]:.3f},{m["sha256"]},{m["rows"]},'
            f'{m["parsed"]},{m["replayed"]},{m["parse_errors"]},{m["replay_errors"]},'
            f'{m["unknown_ids"]},{m["new_sets"]},{m["dup_sets"]}\n'
            for m in manifest))

    if a.stats_only:
        print("[stats-only] no pool written", flush=True)
        return

    # ---- filtering + selection ----
    kept = {}
    sel_stats = defaultdict(int)
    per_puzzle_selection = []
    for pid in puzzles:
        bset = base[pid]["set"]
        bcost = base_costs[pid]
        entries = []
        for e in per[pid].values():
            e["set"] = set(e["values"])
            e["key"] = tuple(sorted(e["values"]))
            if e["size"] > bcost + a.margin:
                sel_stats["drop_too_large"] += 1
                continue
            if e["size"] == bcost and e["set"] == bset:
                sel_stats["drop_equal_base"] += 1
                continue
            entries.append(e)
        sel_stats["candidates_after_filter"] += len(entries)
        chosen, info = select_for_puzzle(entries, bset, bcost, a.cap,
                                         a.close_slots, a.close_margin)
        kept[pid] = chosen
        sel_stats["kept"] += len(chosen)
        per_puzzle_selection.append(dict(
            id=pid, base_len=base_lens[pid], base_cost=bcost,
            unique_raw=len(per[pid]), after_filter=len(entries),
            kept=len(chosen), close_kept=info["close"],
            min_kept_size=min((e["size"] for e in chosen), default=0),
            max_kept_size=max((e["size"] for e in chosen), default=0),
            min_jaccard=round(min((jaccard(bset, e["set"]) for e in chosen), default=1.0), 4),
        ))

    pool_path = outdir / "variants.jsonl"
    n_records = 0
    n_puzzles = 0
    with open(pool_path, "w") as fh:
        for pid in puzzles:
            chosen = kept[pid]
            if chosen:
                n_puzzles += 1
            for e in chosen:
                rec = {"id": pid, "values": e["values"]}
                fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
                n_records += 1

    # ---- manifest with filter rule and counts ----
    manifest_obj = dict(
        generated_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        base_csv=str(Path(a.base).resolve()),
        base_sha256=sha256_file(Path(a.base)),
        base_score=sum(base_lens.values()),
        base_value_set_total=sum(base_costs.values()),
        scan=dict(roots=list(SCAN_ROOTS), exclude_prefixes=list(EXCLUDE_PREFIXES),
                  files=len(files), bytes=sum(m["bytes"] for m in manifest),
                  rows=totals["rows"], parsed=totals["parsed"],
                  replayed=totals["replayed"], ops=totals["ops"],
                  parse_errors=totals["parse_errors"],
                  replay_errors=totals["replay_errors"],
                  unknown_ids=totals["unknown_ids"],
                  scan_seconds=totals["scan_seconds"],
                  csv_only_unique_sets=csv_only_unique),
        legacy=dict(paths=[m["path"] for m in legacy_manifest],
                    records=sum(m["records"] for m in legacy_manifest),
                    new_sets=sum(m["new_sets"] for m in legacy_manifest),
                    replay_errors=sum(m["replay_errors"] for m in legacy_manifest),
                    sources=legacy_manifest),
        filter=dict(rule="|values| <= base_value_set_cost + margin, set != base value set; "
                         "then diversity-aware per-puzzle cap",
                    margin=a.margin, cap=a.cap, close_slots=a.close_slots,
                    close_margin=a.close_margin),
        raw=raw_summary,
        selection=dict(sel_stats),
        pool=dict(records=n_records, puzzles=n_puzzles,
                  bytes=pool_path.stat().st_size,
                  sha256=sha256_file(pool_path)),
        wall_seconds=round(time.time() - t_start, 1),
    )
    (outdir / "pool_manifest.json").write_text(
        json.dumps(manifest_obj, indent=2, ensure_ascii=False) + "\n")
    with open(outdir / "pool_per_puzzle.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(per_puzzle_selection[0].keys()))
        w.writeheader()
        for r in per_puzzle_selection:
            w.writerow(r)
    print(json.dumps(dict(selection=dict(sel_stats), pool=manifest_obj["pool"]), indent=2), flush=True)


if __name__ == "__main__":
    main()
