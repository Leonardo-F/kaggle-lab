#!/usr/bin/env python3
"""V17 R06: second-seed (604718) full reconnect on F1=135,330 and H2=134,972.

Reads the R04 F final chain and R05 H final chain, the R06 outputs and their
Python/BigInt replay reports, then writes docs/reports/v17-r06/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r06_second.py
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

RUN = ROOT / "experiments/v17-r06-second"
OUT = ROOT / "docs/reports/v17-r06"
R04_ROWS = ROOT / "docs/reports/v17-r04/rows.csv"
R05_ROWS = ROOT / "docs/reports/v17-r05/rows.csv"
F1 = ROOT / "submissions/joint-fresh-score-135330.csv"
H2 = ROOT / "submissions/joint-hybrid-score-134972.csv"
SEED = 604718
PARAMS = ["1620", "12", "7", "4", "2", "7", "310"]
JOBS = 10
STAGE = {"F": "strongF2", "H": "strongH2"}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def read_programs(path: Path) -> dict[str, list]:
    with path.open(newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def parse_lineage(text: str) -> list[tuple[str, int]]:
    return [(t.rsplit("=", 1)[0], int(t.rsplit("=", 1)[1])) for t in text.split(">")]


def fmt(lineage: list[tuple[str, int]]) -> str:
    return ">".join(f"{a}={b}" for a, b in lineage)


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
    official = {r["id"]: r for r in read_rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = list(official)
    f1 = read_programs(F1)
    h2 = read_programs(H2)
    f2 = read_programs(RUN / "F2.csv")
    h2n = read_programs(RUN / "H2.csv")
    assert list(f1) == list(h2) == list(f2) == list(h2n) == ids

    r04 = read_rows(R04_ROWS)
    r05 = read_rows(R05_ROWS)
    fbase = {r["id"]: r for r in r04 if r["route"] == "F" and r["stage_order"] == "2"}
    hbase = {r["id"]: r for r in r05 if r["route"] == "H" and r["stage_order"] == "3"}
    assert set(fbase) == set(hbase) == set(ids)
    for pid in ids:
        assert int(fbase[pid]["after_steps"]) == len(f1[pid])
        assert fbase[pid]["program_sha256"] == digest(f1[pid])
        assert int(hbase[pid]["after_steps"]) == len(h2[pid])
        assert hbase[pid]["program_sha256"] == digest(h2[pid])

    out = {"F": f2, "H": h2n}
    base_prog = {"F": f1, "H": h2}
    base_alias = {"F": "F1@submissions/joint-fresh-score-135330.csv",
                  "H": "H2@submissions/joint-hybrid-score-134972.csv"}
    base_sha = {"F": sha(F1), "H": sha(H2)}
    out_path = {"F": RUN / "F2.csv", "H": RUN / "H2.csv"}
    out_sha = {line: sha(out_path[line]) for line in ("F", "H")}

    validation = {}
    for line in ("F", "H"):
        py = json.loads((RUN / f"{line}2.python.json").read_text())
        bi = json.loads((RUN / f"{line}2.bigint.json").read_text())
        assert py["validated"] == 1000 and bi["validated"] == 1000, line
        assert py["puzzles"] == 1000 and bi["puzzles"] == 1000, line
        assert all(bi[k] == v for k, v in py.items()), line
        assert py["puzzles_sha256"] == (
            "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428")
        assert py["submission_sha256"] == out_sha[line], line
        recomputed = verify(ROOT / "data/puzzles.csv", out_path[line])
        assert all(py[k] == v for k, v in recomputed.items()), line
        validation[line] = {"csv_sha256": out_sha[line], "score": py["score"],
                            "max_steps": py["max_steps"], "validated": 1000,
                            "python_bigint_equal": True,
                            "simulator_sha256": bi["simulator_sha256"]}

    rows = []
    accounting = {}
    rec_stats = {}
    for line in ("F", "H"):
        stage = STAGE[line]
        base_map = fbase if line == "F" else hbase
        improved = saved = 0
        by_stratum = Counter()
        root_counter = Counter()
        last_counter = Counter()
        for pid in ids:
            b = base_map[pid]
            bsteps = int(b["after_steps"])
            bsha = b["program_sha256"]
            blineage = parse_lineage(b["lineage"])
            assert bsteps == len(base_prog[line][pid]) and bsha == digest(base_prog[line][pid])
            assert blineage[-1][1] == bsteps
            prog = out[line][pid]
            asteps, asha = len(prog), digest(prog)
            assert asteps <= bsteps, (line, pid)
            is_imp = asteps < bsteps
            if is_imp:
                new_lineage = blineage + [(stage, asteps)]
                improved += 1
                saved += bsteps - asteps
                by_stratum[strata[pid]] += bsteps - asteps
                status, reason = "selected", f"{stage} 严格缩短 {bsteps - asteps} 步"
                cand_steps, cand_sha = asteps, asha
            else:
                assert asha == bsha, (line, pid)
                new_lineage = blineage
                status, reason = "unobservable", "未严格缩短；run.py 只保留胜者，落选候选不可观察"
                cand_steps, cand_sha = "", ""
            assert all(a[1] > c[1] for a, c in zip(new_lineage, new_lineage[1:]))
            assert new_lineage[-1][1] == asteps
            root_counter[new_lineage[0][0]] += 1
            last_counter[new_lineage[-1][0]] += 1
            rows.append(dict(
                run_id="v17-r06", split="full1000", route=line, arm="R06-second", id=pid,
                stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                input_refs=f"{base_alias[line]}:{bsha}",
                seed="", before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps="", candidate_program_sha256="",
                after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                lineage=fmt(blineage), cpu_seconds="", status="base",
                reason="本轮起点（继承 R04 F / R05 H 的来源链）",
            ))
            rows.append(dict(
                run_id="v17-r06", split="full1000", route=line, arm="R06-second", id=pid,
                stratum=strata[pid], stage_order=2, stage_id=stage, kind="optimizer",
                input_refs=(f"{base_alias[line]}:{bsha}|{stage}@experiments/v17-r06-second/"
                            f"{line}2.csv:{asha if is_imp else 'unobservable'}"),
                seed=child_seed(pid),
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps=cand_steps, candidate_program_sha256=cand_sha,
                after_steps=asteps, program_sha256=asha,
                net_saved=bsteps - asteps, selected=int(is_imp),
                root=new_lineage[0][0], source=(stage if is_imp else b["source"]),
                last=new_lineage[-1][0], lineage=fmt(new_lineage),
                cpu_seconds="", status=status, reason=reason,
            ))
        accounting[line] = {
            "base": sum(int(base_map[k]["after_steps"]) for k in ids),
            "after": sum(len(out[line][k]) for k in ids),
            "optimizer_saved": saved, "optimizer_wins": improved,
            "by_stratum": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
            "roots_after": dict(root_counter.most_common()),
            "last_after": dict(last_counter.most_common()),
        }
        rep = json.loads((RUN / f"{line}2.json").read_text())
        assert rep["optimizer_saved"] == saved and rep["optimizer_wins"] == improved
        cnt = Counter()
        for v in rep["rows"].values():
            for k, val in v.get("stats", {}).items():
                cnt[k] += int(val)
        rec_stats[line] = dict(cnt)

    # Ledger invariants.
    by_key = {}
    for r in rows:
        by_key.setdefault((r["route"], r["id"]), []).append(r)
    for (line, pid), rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert len(rs) == 2
        assert int(rs[0]["after_steps"]) == int(rs[1]["before_steps"])
        assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
        assert int(rs[1]["net_saved"]) == int(rs[1]["before_steps"]) - int(rs[1]["after_steps"])
        assert int(rs[1]["selected"]) == int(int(rs[1]["net_saved"]) > 0)
        assert rs[1]["program_sha256"] == digest(out[line][pid])
        assert int(rs[1]["after_steps"]) == len(out[line][pid])
    for line in ("F", "H"):
        assert sum(int(r["net_saved"]) for r in rows if r["route"] == line) == (
            accounting[line]["base"] - accounting[line]["after"])

    fwins = [k for k in ids if len(out["F"][k]) < len(out["H"][k])]
    hwins = [k for k in ids if len(out["H"][k]) < len(out["F"][k])]
    envelope = sum(min(len(out["F"][k]), len(out["H"][k])) for k in ids)
    fresh_roots = {parse_lineage(fbase[k]["lineage"])[0][0] for k in ids}
    for r in rows:
        if r["route"] == "F":
            assert r["root"] in fresh_roots

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    fscore = accounting["F"]["after"]
    hscore = accounting["H"]["after"]
    summary = {
        "round": "V17 R06",
        "title": "第二轮 seed 604718 的 strong reconnect：F1 135,330→F2，H2 134,972→H3",
        "config": {
            "tool": "research/joint-search/reconnect",
            "binary_sha256": sha(RUN / "tools/reconnect"),
            "manifest": json.loads((RUN / "tools/reconnect.json").read_text()),
            "seed": SEED, "params": PARAMS, "jobs": JOBS,
            "note": "与 R04 同 params，seed 换为 604718；F 从 F1、H 从 H2 各自继续，两线隔离。",
        },
        "inputs": {
            "F1": {"path": "submissions/joint-fresh-score-135330.csv",
                   "sha256": base_sha["F"], "score": accounting["F"]["base"]},
            "H2": {"path": "submissions/joint-hybrid-score-134972.csv",
                   "sha256": base_sha["H"], "score": accounting["H"]["base"]},
        },
        "outputs": {
            "F": {"path": f"submissions/joint-fresh-score-{fscore}.csv",
                  "source_path": "experiments/v17-r06-second/F2.csv",
                  "sha256": out_sha["F"], "score": fscore,
                  "max_steps": max(len(v) for v in out["F"].values())},
            "H": {"path": f"submissions/joint-hybrid-score-{hscore}.csv",
                  "source_path": "experiments/v17-r06-second/H2.csv",
                  "sha256": out_sha["H"], "score": hscore,
                  "max_steps": max(len(v) for v in out["H"].values())},
        },
        "validation": validation,
        "accounting": accounting,
        "cumulative": {
            "F": {"F0": 137137, "current": fscore,
                  "total_saved": 137137 - fscore, "gap_to_131000": fscore - 131000},
            "H": {"H0": 136460, "current": hscore,
                  "total_saved": 136460 - hscore, "gap_to_131000": hscore - 131000},
        },
        "reconnect_stats": rec_stats,
        "timings": {line: parse_time(RUN / f"{line}2.time") for line in ("F", "H")},
        "cross_line_diagnostics": {
            "F_strictly_shorter": len(fwins), "H_strictly_shorter": len(hwins),
            "ties": 1000 - len(fwins) - len(hwins), "envelope_score": envelope,
            "note": "仅诊断；R07 可再做 F→H 逐题融合。",
        },
        "ledger": {"rows": "docs/reports/v17-r06/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows),
                   "note": "本轮 base=F1/H2（继承 R04/R05 完整来源链），stage=strongF2/strongH2。"
                           "总链见 R04/R05 与本轮 rows 首行 lineage。"},
        "conclusion": "",
        "next": "",
    }
    summary["conclusion"] = (
        f"F1 135,330→{fscore}（−{accounting['F']['optimizer_saved']}，"
        f"{accounting['F']['optimizer_wins']} 题）；"
        f"H2 134,972→{hscore}（−{accounting['H']['optimizer_saved']}，"
        f"{accounting['H']['optimizer_wins']} 题）。"
        f"两线各自千题双回放；F 距 131,000 差 {fscore - 131000}，H 差 {hscore - 131000}。"
    )
    summary["next"] = (
        f"R07：若 F 短于 H（{len(fwins)} 题），将 F2 逐题融合进 H3；"
        "然后再评估是否还需第三轮优化或收尾。"
    )
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({
        "accounting": accounting, "cumulative": summary["cumulative"],
        "cross": summary["cross_line_diagnostics"], "timings": summary["timings"],
        "validation": validation,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
