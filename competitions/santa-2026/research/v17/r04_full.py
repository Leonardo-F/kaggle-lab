#!/usr/bin/env python3
"""V17 R04: full-scale M0 rebuild reconnect, per-puzzle ledger and summary.

Reads experiments/v17-r03-full/{Fstrong,Hstrong}.csv plus their Python/BigInt
replay reports, the base archives and the committed provenance table, then
writes docs/reports/v17-r04/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r04_full.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest, verify  # noqa: E402
from inputs import starts, has_band  # noqa: E402

RUN = ROOT / "experiments/v17-r03-full"
OUT = ROOT / "docs/reports/v17-r04"
BASE_ROWS = ROOT / "docs/reports/joint-search/rows.csv"
F0 = ROOT / "submissions/joint-fresh-score-137137.csv"
H0 = ROOT / "submissions/joint-hybrid-score-136460.csv"
SEED = 604717
PARAMS = ["1620", "12", "7", "4", "2", "7", "310"]
JOBS = 10
STAGE = {"F": "strongF", "H": "strongH"}
F0_ALIAS = "F0@submissions/joint-fresh-score-137137.csv"
H0_ALIAS = "H0@submissions/joint-hybrid-score-136460.csv"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open(newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def read_programs(path: Path) -> dict[str, list]:
    with path.open(newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def parse_lineage(text: str) -> tuple[tuple[str, int], ...]:
    out = []
    for token in text.split(">"):
        name, value = token.rsplit("=", 1)
        out.append((name, int(value)))
    return tuple(out)


def fmt_lineage(x) -> str:
    return ">".join(f"{name}={value}" for name, value in x)


def child_seed(pid: str) -> int:
    return (SEED + int(digest(pid)[:8], 16)) & 0xFFFFFFFF


def parse_time(path: Path) -> dict:
    out = {}
    for line in path.read_text().splitlines():
        bits = line.split()
        if len(bits) == 2 and bits[0] in ("real", "user", "sys"):
            out[bits[0]] = float(bits[1])
    assert set(out) == {"real", "user", "sys"}, (path, out)
    return out


def main() -> None:
    base = read_rows(BASE_ROWS)
    official = read_rows(ROOT / "data/puzzles.csv")
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    f0 = read_programs(F0)
    h0 = read_programs(H0)
    ids = list(f0)
    assert list(h0) == ids and list(base) == ids
    starts_prog = {"F": f0, "H": h0}
    start_sha = {"F": sha(F0), "H": sha(H0)}

    out_prog = {line: read_programs(RUN / f"{line}strong.csv") for line in ("F", "H")}
    for line in ("F", "H"):
        assert list(out_prog[line]) == ids
    out_sha = {line: sha(RUN / f"{line}strong.csv") for line in ("F", "H")}
    alias0 = {"F": F0_ALIAS, "H": H0_ALIAS}

    # Independent dual replay comparison for the two new full outputs.
    validation = {}
    for line in ("F", "H"):
        py = json.loads((RUN / f"{line}strong.python.json").read_text())
        bi = json.loads((RUN / f"{line}strong.bigint.json").read_text())
        assert py["validated"] == 1000 and bi["validated"] == 1000, line
        assert py["puzzles"] == 1000 and bi["puzzles"] == 1000, line
        assert all(bi[k] == v for k, v in py.items()), line
        assert py["puzzles_sha256"] == (
            "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428")
        assert py["submission_sha256"] == out_sha[line], line
        # Recompute with the repository verifier as an independent check.
        recomputed = verify(ROOT / "data/puzzles.csv", RUN / f"{line}strong.csv")
        assert all(py[k] == v for k, v in recomputed.items()), line
        validation[line] = {
            "csv_sha256": out_sha[line], "score": py["score"], "max_steps": py["max_steps"],
            "validated": py["validated"], "python_bigint_equal": True,
            "simulator_sha256": bi["simulator_sha256"],
        }

    rows = []
    stats_by_line = {}
    summary_accounting = {}
    for line in ("F", "H"):
        stage = STAGE[line]
        base_key = "fresh" if line == "F" else "best"
        improved = 0
        saved = 0
        by_stratum = Counter()
        root_counter = Counter()
        last_counter = Counter()
        rec_stats = Counter()
        for pid in ids:
            b = base[pid]
            bsteps = int(b[f"{base_key}_steps"])
            bsha = b[f"{base_key}_program_sha256"]
            blineage = parse_lineage(b[f"{base_key}_lineage"])
            assert blineage[0][0] == b[f"{base_key}_root"]
            assert blineage[-1][0] == b[f"{base_key}_last"]
            assert blineage[-1][1] == bsteps
            assert digest(starts_prog[line][pid]) == bsha
            prog = out_prog[line][pid]
            asteps = len(prog)
            asha = digest(prog)
            assert asteps <= bsteps, (line, pid, asteps, bsteps)
            is_improved = asteps < bsteps
            if is_improved:
                new_lineage = blineage + ((stage, asteps),)
                improved += 1
                saved += bsteps - asteps
                by_stratum[strata[pid]] += bsteps - asteps
                root_counter[new_lineage[0][0]] += 1
                last_counter[stage] += 1
                status = "selected"
                reason = f"{stage} 严格缩短 {bsteps - asteps} 步"
                cand_steps = asteps
                cand_sha = asha
            else:
                assert asha == bsha, (line, pid, "unexpected equal-length rewrite")
                new_lineage = blineage
                root_counter[new_lineage[0][0]] += 1
                last_counter[new_lineage[-1][0]] += 1
                status = "unobservable"
                reason = "未严格缩短；run.py 只保留胜者，落选候选不可观察"
                cand_steps = ""
                cand_sha = ""
            assert all(x[1] > y[1] for x, y in zip(new_lineage, new_lineage[1:]))
            assert new_lineage[-1][1] == asteps
            rows.append(dict(
                run_id="v17-r04", split="full1000", route=line, arm="R04-strong", id=pid,
                stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                input_refs=f"{alias0[line]}:{bsha}",
                seed="", before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps="", candidate_program_sha256="",
                after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                root=blineage[0][0], source=("fresh-archive" if line == "F" else "hybrid-archive"),
                last=blineage[-1][0], lineage=fmt_lineage(blineage),
                cpu_seconds="", status="base", reason="起点",
            ))
            rows.append(dict(
                run_id="v17-r04", split="full1000", route=line, arm="R04-strong", id=pid,
                stratum=strata[pid], stage_order=2, stage_id=stage, kind="optimizer",
                input_refs=(f"{alias0[line]}:{bsha}|{stage}@experiments/v17-r03-full/"
                            f"{line}strong.csv:{asha if is_improved else 'unobservable'}"),
                seed=child_seed(pid),
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps=cand_steps, candidate_program_sha256=cand_sha,
                after_steps=asteps, program_sha256=asha,
                net_saved=bsteps - asteps, selected=int(is_improved),
                root=new_lineage[0][0], source=(stage if is_improved else
                                                 ("fresh-archive" if line == "F" else "hybrid-archive")),
                last=new_lineage[-1][0], lineage=fmt_lineage(new_lineage),
                cpu_seconds="", status=status, reason=reason,
            ))
        summary_accounting[line] = {
            "base": sum(int(base[k][f"{base_key}_steps"]) for k in ids),
            "after": sum(len(out_prog[line][k]) for k in ids),
            "optimizer_saved": saved, "optimizer_wins": improved,
            "by_stratum": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
            "roots_after": dict(root_counter.most_common()),
            "last_after": dict(last_counter.most_common()),
        }
        stats_by_line[line] = {"improved": improved, "saved": saved}
        # aggregate C++ reconnect counters from run.py report rows
        report = json.loads((RUN / f"{line}strong.json").read_text())
        for v in report["rows"].values():
            for k, val in v.get("stats", {}).items():
                rec_stats[k] += int(val)
        stats_by_line[line]["reconnect_stats"] = dict(rec_stats)
        stats_by_line[line]["report_optimizer_saved"] = report["optimizer_saved"]
        stats_by_line[line]["report_optimizer_wins"] = report["optimizer_wins"]
        assert report["optimizer_saved"] == saved
        assert report["optimizer_wins"] == improved

    # Cross-line envelope diagnostics only: never merged into either route here.
    fwins = [k for k in ids if len(out_prog["F"][k]) < len(out_prog["H"][k])]
    hwins = [k for k in ids if len(out_prog["H"][k]) < len(out_prog["F"][k])]
    ties = len(ids) - len(fwins) - len(hwins)
    envelope = sum(min(len(out_prog["F"][k]), len(out_prog["H"][k])) for k in ids)

    # ledger invariants
    by_key = {}
    for r in rows:
        by_key.setdefault((r["route"], r["id"]), []).append(r)
    for (line, pid), rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert len(rs) == 2
        assert rs[0]["after_steps"] == rs[1]["before_steps"]
        assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
        assert rs[1]["net_saved"] == rs[1]["before_steps"] - rs[1]["after_steps"]
        assert rs[1]["selected"] == int(rs[1]["net_saved"] > 0)
        assert rs[1]["program_sha256"] == digest(out_prog[line][pid])
        assert rs[1]["after_steps"] == len(out_prog[line][pid])
        assert str(rs[1]["lineage"]).split(">")[-1].split("=")[1] == str(rs[1]["after_steps"])
    for line in ("F", "H"):
        assert sum(int(r["net_saved"]) for r in rows if r["route"] == line) == (
            summary_accounting[line]["base"] - summary_accounting[line]["after"])
    fresh_roots = {parse_lineage(base[k]["fresh_lineage"])[0][0] for k in ids}
    for r in rows:
        if r["route"] == "F":
            assert r["root"] in fresh_roots, r

    OUT.mkdir(parents=True, exist_ok=True)
    fields = ["run_id", "split", "route", "arm", "id", "stratum", "stage_order", "stage_id",
              "kind", "input_refs", "seed", "before_steps", "before_program_sha256",
              "candidate_steps", "candidate_program_sha256", "after_steps", "program_sha256",
              "net_saved", "selected", "root", "source", "last", "lineage", "cpu_seconds",
              "status", "reason"]
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    summary = {
        "round": "V17 R04",
        "title": "M0 重建配置全量扩样：reconnect seed 604717 params 1620 12 7 4 2 7 310，F0/H0 各自 1,000 题",
        "config": {
            "tool": "research/joint-search/reconnect",
            "binary_sha256": sha(RUN / "tools/reconnect"),
            "manifest": json.loads((RUN / "tools/reconnect.json").read_text()),
            "seed": SEED, "params": PARAMS, "jobs": JOBS,
            "note": "与 V17 R01 64 题探针同配置同种子；全量 1,000 题各自从 F0/H0 出发，两线隔离。",
        },
        "inputs": {
            "F0": {"path": "submissions/joint-fresh-score-137137.csv",
                   "sha256": start_sha["F"],
                   "score": sum(len(f0[k]) for k in ids)},
            "H0": {"path": "submissions/joint-hybrid-score-136460.csv",
                   "sha256": start_sha["H"],
                   "score": sum(len(h0[k]) for k in ids)},
        },
        "outputs": {
            "F": {"path": f"submissions/joint-fresh-score-{summary_accounting['F']['after']}.csv",
                  "source_path": "experiments/v17-r03-full/Fstrong.csv",
                  "sha256": out_sha["F"], "score": summary_accounting["F"]["after"],
                  "max_steps": max(len(out_prog["F"][k]) for k in ids)},
            "H": {"path": f"submissions/joint-hybrid-score-{summary_accounting['H']['after']}.csv",
                  "source_path": "experiments/v17-r03-full/Hstrong.csv",
                  "sha256": out_sha["H"], "score": summary_accounting["H"]["after"],
                  "max_steps": max(len(out_prog["H"][k]) for k in ids)},
        },
        "validation": validation,
        "accounting": summary_accounting,
        "reconnect_stats": stats_by_line,
        "timings": {line: parse_time(RUN / f"{line}strong.time") for line in ("F", "H")},
        "cross_line_diagnostics": {
            "F_strictly_shorter": len(fwins), "H_strictly_shorter": len(hwins),
            "ties": ties, "envelope_score": envelope,
            "note": "仅诊断，未合并；F/H 各自结果分列。",
        },
        "ledger": {"rows": "docs/reports/v17-r04/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows)},
        "conclusion": "",
        "next": "",
    }
    summary["conclusion"] = (
        f"F0 137,137→{summary_accounting['F']['after']}"
        f"（−{summary_accounting['F']['optimizer_saved']}，{summary_accounting['F']['optimizer_wins']} 题）；"
        f"H0 136,460→{summary_accounting['H']['after']}"
        f"（−{summary_accounting['H']['optimizer_saved']}，{summary_accounting['H']['optimizer_wins']} 题）。"
        "两线各自从原起点优化，未交叉；均通过千题 Python+BigInt 双回放。"
    )
    summary["next"] = (
        f"若 F 有题短于 H（F<H {len(fwins)} 题），可按 H 线做一次逐题融合（记 fusion 净贡献），"
        "另对 F 线执行 E2 B1 全量扩样或新 seed 复跑；H 线不再用 E2 B1/B2。"
    )
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({
        "accounting": summary_accounting,
        "reconnect_stats": stats_by_line,
        "cross": summary["cross_line_diagnostics"],
        "timings": summary["timings"],
        "validation": validation,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
