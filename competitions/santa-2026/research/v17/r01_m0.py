#!/usr/bin/env python3
"""V17 R01 (M0): rebuild the documented 64-problem probe ledger.

Reads only local run outputs under experiments/v17-r01-m0/ and the committed
Git-archive provenance table. Writes docs/reports/v17-r01/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r01_m0.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest  # noqa: E402
from inputs import starts, has_band  # noqa: E402

F0_PATH = ROOT / "submissions/joint-fresh-score-137137.csv"
H0_PATH = ROOT / "submissions/joint-hybrid-score-136460.csv"
PROBE = ROOT / "experiments/v17-r01-m0"
BASE_ROWS = ROOT / "docs/reports/joint-search/rows.csv"
OUT = ROOT / "docs/reports/v17-r01"
SEED = 604717
PARAMS = ["1620", "12", "7", "4", "2", "7", "310"]
TAKE = 64
JOBS = 8

RUN_ID = "v17-r01"
SPLIT = "m0-probe64"


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def read_programs(path: Path) -> dict[str, object]:
    with path.open(newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def read_rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def parse_lineage(text: str) -> tuple[tuple[str, int], ...]:
    out = []
    for token in text.split(">"):
        name, value = token.rsplit("=", 1)
        out.append((name, int(value)))
    return tuple(out)


def fmt_lineage(lineage: tuple[tuple[str, int], ...]) -> str:
    return ">".join(f"{name}={value}" for name, value in lineage)


@dataclass(frozen=True, slots=True)
class Line:
    steps: int
    code: str
    lineage: tuple[tuple[str, int], ...]
    source: str
    file: str  # alias@relative path for the program's own file

    @property
    def root(self) -> str:
        return self.lineage[0][0]

    @property
    def last(self) -> str:
        return self.lineage[-1][0]


def child_seed(puzzle_id: str) -> int:
    return (SEED + int(digest(puzzle_id)[:8], 16)) & 0xFFFFFFFF


def step_guard(line: Line) -> None:
    assert all(a[1] > b[1] for a, b in zip(line.lineage, line.lineage[1:])), line
    assert line.lineage[-1][1] == line.steps, line
    assert line.root == line.lineage[0][0]


def max_logged_seconds(path: Path) -> float | None:
    if not path.exists():
        return None
    values = [float(x) for x in re.findall(r"saved ([0-9.]+)s", path.read_text())]
    return max(values) if values else None


def stratum(row: dict[str, str]) -> str:
    if starts(row) > 40:
        return "independent"
    if has_band(row):
        return "bands"
    return "compact"


def main() -> None:
    program_paths = {
        "F0": F0_PATH,
        "H0": H0_PATH,
        "freshProbe": PROBE / "freshProbe.csv",
        "hybridProbe": PROBE / "hybridProbe.csv",
        "union": PROBE / "union.csv",
        "mixed": PROBE / "mixed.csv",
    }
    programs = {name: read_programs(path) for name, path in program_paths.items()}
    ids = list(programs["F0"])
    for name, progs in programs.items():
        assert list(progs) == ids, name
    # Read the official puzzle table for all 1000 strata.
    with (ROOT / "data/puzzles.csv").open(newline="") as f:
        official = {r["id"]: r for r in csv.DictReader(f)}
        starts_band = {k: (starts(r), has_band(r)) for k, r in official.items()}
    strata = {k: ("independent" if starts_band[k][0] > 40
                  else "bands" if starts_band[k][1] else "compact") for k in ids}
    assert strata == {k: stratum(official[k]) for k in ids}

    base = read_rows(BASE_ROWS)
    assert list(base) == ids
    selected = set(sorted(ids, key=digest)[:TAKE])
    assert len(selected) == TAKE

    def from_program(name: str, pid: str, lineage, source: str) -> Line:
        code = json.dumps(programs[name][pid], separators=(",", ":"), sort_keys=True)
        steps = len(programs[name][pid])
        return Line(steps, digest(programs[name][pid]), tuple(lineage), source,
                    f"{name}@experiments/v17-r01-m0/{name}.csv")

    # Trailing hashes and paths used in input_refs.
    hashes = {name: sha(path) for name, path in program_paths.items()}
    f0_alias = "F0@submissions/joint-fresh-score-137137.csv"
    h0_alias = "H0@submissions/joint-hybrid-score-136460.csv"
    rows_out: list[dict[str, object]] = []
    stats = Counter()

    for pid in ids:
        b = base[pid]
        sm = strata[pid]
        in_probe = pid in selected
        cseed = child_seed(pid) if in_probe else ""

        # Provenance strings come from the already checked Git-archive table.
        fline = parse_lineage(b["fresh_lineage"])
        hline = parse_lineage(b["best_lineage"])
        assert fline[0][0] == b["fresh_root"] and fline[-1][0] == b["fresh_last"]
        assert fline[-1][1] == int(b["fresh_steps"])
        assert hline[0][0] == b["best_root"] and hline[-1][0] == b["best_last"]
        assert hline[-1][1] == int(b["best_steps"])
        fbase = Line(int(b["fresh_steps"]), b["fresh_program_sha256"], fline,
                     "fresh-archive", "F0@submissions/joint-fresh-score-137137.csv")
        hbase = Line(int(b["best_steps"]), b["best_program_sha256"], hline,
                     "hybrid-archive", "H0@submissions/joint-hybrid-score-136460.csv")
        step_guard(fbase)
        step_guard(hbase)

        def emit(stage_order, stage_id, kind, before, candidate, after, sim,
                 seed, status, reason, refs):
            rows_out.append(dict(
                run_id=RUN_ID, split=SPLIT, route=route, arm="M0-rebuild", id=pid,
                stratum=sm, stage_order=stage_order, stage_id=stage_id, kind=kind,
                input_refs=refs, seed=seed,
                before_steps=before.steps,
                before_program_sha256=before.code if before else "",
                candidate_steps="" if candidate is None else candidate.steps,
                candidate_program_sha256="" if candidate is None else candidate.code,
                after_steps=after.steps, program_sha256=after.code,
                net_saved=(before.steps - after.steps) if before else 0,
                selected=sim, root=after.root, source=after.source, last=after.last,
                lineage=fmt_lineage(after.lineage), cpu_seconds="", status=status,
                reason=reason,
            ))
            stats[f"{route}:{stage_id}:{status}"] += 1
            stats[f"{route}:{stage_id}:saved"] += (before.steps - after.steps) if before else 0

        # ---------------- F route: F0 -> freshProbe ----------------
        route = "F"
        emit(1, "base", "base", fbase, None, fbase, 0, "", "base", "起点", 
             f"{f0_alias}:{hashes['F0']}|rows@docs/reports/joint-search/rows.csv:{sha(BASE_ROWS)}")
        prog = programs["freshProbe"][pid]
        cand_steps = len(prog)
        cand_code = digest(prog)
        if cand_steps < fbase.steps:
            assert in_probe
            cline = fbase.lineage + (("freshProbe", cand_steps),)
            cand = Line(cand_steps, cand_code, cline, "freshProbe", "freshProbe@experiments/v17-r01-m0/freshProbe.csv")
            after = cand
            sel = 1
            status = "selected"
            reason = f"freshProbe 短路 {fbase.steps - cand_steps} 步"
            cand_ref = f"{f0_alias}:{hashes['F0']}|freshProbe@experiments/v17-r01-m0/freshProbe.csv:{hashes['freshProbe']}"
        elif in_probe:
            # run.py only exports the better of base and candidate; an unimproved
            # candidate is not observable separately from the retained base.
            after = fbase
            cand = None
            sel = 0
            status = "unobservable"
            reason = "探针内但未严格缩短；run.py 仅保留胜者，落选候选不可观察"
            cand_ref = f"{f0_alias}:{hashes['F0']}|freshProbe@experiments/v17-r01-m0/freshProbe.csv:{hashes['freshProbe']}"
        else:
            after = fbase
            cand = Line(fbase.steps, fbase.code, fbase.lineage, fbase.source, fbase.file)
            sel = 0
            status = "inherit"
            reason = "不在 take-64 抽样内，原样继承"
            cand_ref = f"{f0_alias}:{hashes['F0']}"
        step_guard(after)
        emit(2, "optimizer_freshProbe", "optimizer", fbase, cand, after, sel,
             cseed, status, reason, cand_ref)

        # ---------------- H route: H0 -> (F0) -> freshProbe -> hybridProbe ----------------
        route = "H"
        emit(1, "base", "base", hbase, None, hbase, 0, "", "base", "起点",
             f"{h0_alias}:{hashes['H0']}|rows@docs/reports/joint-search/rows.csv:{sha(BASE_ROWS)}")
        # stage 2: import the complete F0 program (first input order: H0 first).
        f0p = programs["F0"][pid]
        f0_line = Line(len(f0p), digest(f0p), fbase.lineage, "F0-archive",
                       "F0@submissions/joint-fresh-score-137137.csv")
        fused, fsel = ((f0_line, 1) if f0_line.steps < hbase.steps else (hbase, 0))
        emit(2, "fusion_F0", "fusion", hbase, f0_line, fused, fsel, "", "selected" if fsel else "inherit",
             f"F0 更短 {hbase.steps - f0_line.steps} 步" if fsel else "F0 等长或更长，保留 H0",
             f"{h0_alias}:{hashes['H0']}|{f0_alias}:{hashes['F0']}")
        # stage 3: import the optimized independent probe (F0 + freshProbe on 64).
        fp = programs["freshProbe"][pid]
        fp_steps = len(fp)
        if fp_steps < int(b["fresh_steps"]):
            fp_line = fbase.lineage + (("freshProbe", fp_steps),)
            fp_source = "freshProbe"
        else:
            fp_line = fbase.lineage
            fp_source = "fresh-archive"
        fp_cand = Line(fp_steps, digest(fp), fp_line, fp_source,
                       "freshProbe@experiments/v17-r01-m0/freshProbe.csv")
        union, usel = ((fp_cand, 1) if fp_cand.steps < fused.steps else (fused, 0))
        emit(3, "fusion_freshProbe", "fusion", fused, fp_cand, union, usel, cseed,
             "selected" if usel else "inherit",
             f"导入 freshProbe，净省 {fused.steps - fp_cand.steps} 步" if usel
             else "freshProbe 等长或更长，保留当前程序",
             f"{fused.file}:{fused.code}|freshProbe@experiments/v17-r01-m0/freshProbe.csv:{hashes['freshProbe']}")
        step_guard(union)
        # stage 4: optimized hybrid candidate hybridProbe (parent H0; 64 probes).
        hp = programs["hybridProbe"][pid]
        if digest(hp) != digest(programs["H0"][pid]):
            hp_steps = len(hp)
            assert hp_steps < int(b["best_steps"])
            hp_line = hline + (("hybridProbe", hp_steps),)
            hp_cand = Line(hp_steps, digest(hp), hp_line, "hybridProbe",
                           "hybridProbe@experiments/v17-r01-m0/hybridProbe.csv")
            mixed, hsel = ((hp_cand, 1) if hp_cand.steps < union.steps else (union, 0))
            hstatus = "selected" if hsel else "inherit"
            hreason = (f"hybridProbe 净省 {union.steps - hp_cand.steps} 步" if hsel
                       else "hybridProbe 未短于当前融合程序，保留当前")
            hcand = hp_cand
            href = (f"{union.file}:{union.code}|hybridProbe@experiments/v17-r01-m0/"
                    f"hybridProbe.csv:{hashes['hybridProbe']}")
        elif in_probe:
            mixed, hsel = union, 0
            hstatus, hreason = "unobservable", "探针内但未严格缩短；run.py 仅保留胜者，候选不可观察"
            hcand = None
            href = (f"{union.file}:{union.code}|hybridProbe@experiments/v17-r01-m0/"
                    f"hybridProbe.csv:{hashes['hybridProbe']}")
        else:
            mixed, hsel = union, 0
            hstatus, hreason = "inherit", "不在 take-64 抽样内，原样继承"
            hcand = None
            href = f"{union.file}:{union.code}"
        step_guard(mixed)
        emit(4, "optimizer_hybridProbe", "optimizer", union, hcand, mixed, hsel,
             cseed, hstatus, hreason, href)

    # ---- invariants ----
    by_key: dict[tuple[str, str], list[dict[str, object]]] = {}
    for row in rows_out:
        by_key.setdefault((str(row["route"]), str(row["id"])), []).append(row)
    assert len(by_key) == 2 * len(ids)
    for key, rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert int(rs[0]["before_steps"]) == int(rs[0]["after_steps"])
        assert int(rs[0]["net_saved"]) == 0
        for a, b2 in zip(rs, rs[1:]):
            assert a["program_sha256"] == b2["before_program_sha256"], key
            assert int(a["after_steps"]) == int(b2["before_steps"]), key
            assert int(b2["net_saved"]) == int(b2["before_steps"]) - int(b2["after_steps"])
            assert int(b2["selected"]) == int(int(b2["net_saved"]) > 0), key
            assert str(b2["lineage"]).split(">")[-1].split("=")[0] == b2["last"]
            assert int(str(b2["lineage"]).split(">")[-1].split("=")[1]) == int(b2["after_steps"])
    final = {"F": "freshProbe", "H": "mixed"}
    for route, out_name in final.items():
        for pid in ids:
            rs = by_key[(route, pid)]
            assert rs[-1]["program_sha256"] == digest(programs[out_name][pid]), (route, pid)
            assert int(rs[-1]["after_steps"]) == len(programs[out_name][pid]), (route, pid)
    # Roots must never acquire a history arm on the F route.
    fresh_roots = {parse_lineage(base[k]["fresh_lineage"])[0][0] for k in ids}
    for row in rows_out:
        if row["route"] == "F":
            assert row["root"] in fresh_roots
    # Sum checks.
    def total(route: str, stage: str) -> int:
        return sum(int(r["net_saved"]) for r in rows_out
                   if r["route"] == route and r["stage_id"] == stage)
    fbase_total = sum(int(base[k]["fresh_steps"]) for k in ids)
    hbase_total = sum(int(base[k]["best_steps"]) for k in ids)
    ftotal = sum(len(programs["freshProbe"][k]) for k in ids)
    htotal = sum(len(programs["mixed"][k]) for k in ids)
    utotal = sum(len(programs["union"][k]) for k in ids)
    assert sum(int(r["net_saved"]) for r in rows_out if r["route"] == "F") == fbase_total - ftotal
    assert sum(int(r["net_saved"]) for r in rows_out if r["route"] == "H") == hbase_total - htotal
    assert total("H", "fusion_F0") == 0
    assert total("F", "optimizer_freshProbe") == fbase_total - ftotal
    assert total("H", "fusion_freshProbe") == hbase_total - utotal
    assert total("H", "optimizer_hybridProbe") == utotal - htotal

    OUT.mkdir(parents=True, exist_ok=True)
    fields = ["run_id", "split", "route", "arm", "id", "stratum", "stage_order", "stage_id",
              "kind", "input_refs", "seed", "before_steps", "before_program_sha256",
              "candidate_steps", "candidate_program_sha256", "after_steps", "program_sha256",
              "net_saved", "selected", "root", "source", "last", "lineage", "cpu_seconds",
              "status", "reason"]
    rows_path = OUT / "rows.csv"
    with rows_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows_out)

    def wins(route: str, stage: str) -> int:
        return sum(int(r["selected"]) for r in rows_out
                   if r["route"] == route and r["stage_id"] == stage)

    def group_saved(route: str, stage: str, group: str) -> int:
        return sum(int(r["net_saved"]) for r in rows_out
                   if r["route"] == route and r["stage_id"] == stage and r["stratum"] == group)

    summary = {
        "round": "V17 R01 (M0)",
        "title": "Work 里程碑复现：原件缺失确认 + milestone.md 64 题最小重建",
        "puzzles_sha256": "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428",
        "base_inputs": {
            "F0": {"path": "submissions/joint-fresh-score-137137.csv", "sha256": hashes["F0"],
                   "score": fbase_total},
            "H0": {"path": "submissions/joint-hybrid-score-136460.csv", "sha256": hashes["H0"],
                   "score": hbase_total},
        },
        "probe": {
            "tool": "research/joint-search/reconnect",
            "binary_sha256": sha(PROBE / "tools/reconnect"),
            "compiler_manifest": json.loads((PROBE / "tools/reconnect.json").read_text()),
            "seed": SEED,
            "params": PARAMS,
            "take": TAKE,
            "jobs": JOBS,
            "selected_ids_sha256": sha_bytes(("\n".join(sorted(selected)) + "\n").encode()),
            "logged_solve_seconds": {
                "freshProbe": max_logged_seconds(PROBE / "freshProbe.log"),
                "hybridProbe": max_logged_seconds(PROBE / "hybridProbe.log"),
                "union": max_logged_seconds(PROBE / "union.log"),
                "mixed": max_logged_seconds(PROBE / "mixed.log"),
            },
            "note": "每个探针题的实际子种子 = (seed + int(sha256_id_JSON[:8],16)) & 0xffffffff，见 rows.seed。",
        },
        "outputs": {
            name: {"path": f"experiments/v17-r01-m0/{name}.csv", "sha256": hashes[name],
                   "score": sum(len(programs[name][k]) for k in ids),
                   "max_steps": max(len(programs[name][k]) for k in ids)}
            for name in ("freshProbe", "hybridProbe", "union", "mixed")
        },
        "accounting": {
            "F": {"base": fbase_total, "after": ftotal,
                  "optimizer_saved": fbase_total - ftotal,
                  "optimizer_wins": wins("F", "optimizer_freshProbe"),
                  "probe_coverage": TAKE},
            "H": {"base": hbase_total, "after_fusion_F0": hbase_total,
                  "after_fusion_freshProbe": utotal, "after_hybridProbe": htotal,
                  "fusion_F0_saved": total("H", "fusion_F0"),
                  "fusion_freshProbe_saved": total("H", "fusion_freshProbe"),
                  "fusion_freshProbe_wins": wins("H", "fusion_freshProbe"),
                  "optimizer_saved": total("H", "optimizer_hybridProbe"),
                  "optimizer_wins": wins("H", "optimizer_hybridProbe"),
                  "total_saved": hbase_total - htotal,
                  "probe_coverage": TAKE},
        },
        "by_stratum": {
            route: {group: {
                "freshProbe_saved": group_saved("F", "optimizer_freshProbe", group)
                if route == "F" else group_saved("H", "fusion_freshProbe", group),
                "hybridProbe_saved": group_saved("H", "optimizer_hybridProbe", group)
                if route == "H" else 0,
            } for group in ("independent", "bands", "compact")}
            for route in ("F", "H")
        },
        "ledger": {
            "rows": "docs/reports/v17-r01/rows.csv", "rows_sha256": sha(rows_path),
            "rows_count": len(rows_out),
            "status_counts": dict(sorted(stats.items())),
            "note": "逐题链：F=F0→freshProbe；H=H0→fusion_F0→fusion_freshProbe→optimizer_hybridProbe。"
                    "失效/去重后的选择净省只计严格缩短；等长保留前项。",
        },
        "work_originals": {
            "status": "not_available",
            "searched": ["git cat-file -t 1d76c28", "git rev-list --all | grep ^1d76c28",
                         "git log --all --full-history --name-only -- *134728* *134631* *135435*",
                         "all refs/remotes/origin trees", "mdfind/local find under home and /tmp"],
            "result": "四份 Work CSV、santa-134631-rows.csv 与提交 1d76c28 均不存在；无法做文件回放或逐题复算。",
        },
        "reproduction_level": {
            "file_replay_git_archive": "passed (audit.py check: F0=137137, H0=136460, Python+BigInt)",
            "file_replay_work_snapshots": "not_run_missing_originals",
            "per_puzzle_work_ledger": "not_run_missing_originals",
            "regenerate_work_milestones": "not_claimed",
            "pipeline_rebuild_64": "passed: F0→137001 (−136, 43 wins); H0→union 136365→mixed 136341 (−119: fusion 95/32, optimizer 24/12)",
        },
        "conclusion": "M0 停在流程复建：两线均有合法增益，不宣称复现 134728/134631/135435，也未恢复原 Work 指纹。"
                      "下一轮按 E2 在当前 F/H 上做同题小批 reconnect 对照。",
        "limits": [
            "本次探针仅 64/1000 题（take 由题目哈希固定）；总分不用于外推千题成绩。",
            "run.py 只导出严格缩短后的程序；探针内未缩短的落选候选不可观察，台账标 unobservable。",
            "未记录单题 CPU 秒；日志的最后累计 wall 秒只作参考（freshProbe ~90.5s, hybridProbe ~86.5s）。",
            "64 题探针配置不是 Work 原算法/原参数；不能称为原 Work 里程碑复现。",
        ],
        "next_steps": [
            "V17 R02：E2-dev 上 A=connect1 配置 vs 同预算 B，F/H 分别裁决；通过后再 E2-check 与全量。",
            "扩样候选：M0 探针的 reconnect 配置（1620 12 7 4 2 7 310）已在 64 题两线均增益，可作后续全量候选。",
        ],
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({k: summary[k] for k in ("accounting", "by_stratum", "reproduction_level")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
