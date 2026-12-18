#!/usr/bin/env python3
"""V17 R09: full-scale reconnect-long on F2=134,835 and H4=134,503.

Reads the R06 F final chain and R07 H final chain, the R09 outputs and their
Python/BigInt replay reports, then writes docs/reports/v17-r09/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r09_long.py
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

RUN = ROOT / "experiments/v17-r09-long"
OUT = ROOT / "docs/reports/v17-r09"
R06_ROWS = ROOT / "docs/reports/v17-r06/rows.csv"
R07_ROWS = ROOT / "docs/reports/v17-r07/rows.csv"
FBASE = ROOT / "submissions/joint-fresh-score-134835.csv"
HBASE = ROOT / "submissions/joint-hybrid-score-134503.csv"
SEED = 347019
PARAMS = ["2600", "17", "7", "5", "2", "9", "520"]
JOBS = 10
STAGE = "reconnect-long"
BASE_ALIAS = {"F": "F2@submissions/joint-fresh-score-134835.csv",
              "H": "H4@submissions/joint-hybrid-score-134503.csv"}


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
    fbase = read_programs(FBASE)
    hbase = read_programs(HBASE)
    fnew = read_programs(RUN / "F3.csv")
    hnew = read_programs(RUN / "H3.csv")
    assert list(fbase) == list(hbase) == list(fnew) == list(hnew) == ids

    r06 = read_rows(R06_ROWS)
    r07 = read_rows(R07_ROWS)
    fb = {r["id"]: r for r in r06 if r["route"] == "F" and r["stage_order"] == "2"}
    hb = {r["id"]: r for r in r07 if r["route"] == "H" and r["stage_order"] == "3"}
    assert set(fb) == set(hb) == set(ids)
    for pid in ids:
        assert int(fb[pid]["after_steps"]) == len(fbase[pid])
        assert fb[pid]["program_sha256"] == digest(fbase[pid])
        assert int(hb[pid]["after_steps"]) == len(hbase[pid])
        assert hb[pid]["program_sha256"] == digest(hbase[pid])

    out = {"F": fnew, "H": hnew}
    base_prog = {"F": fbase, "H": hbase}
    base_sha = {"F": sha(FBASE), "H": sha(HBASE)}
    out_path = {"F": RUN / "F3.csv", "H": RUN / "H3.csv"}
    out_sha = {line: sha(out_path[line]) for line in ("F", "H")}

    validation = {}
    for line in ("F", "H"):
        py = json.loads((RUN / f"{line}3.python.json").read_text())
        bi = json.loads((RUN / f"{line}3.bigint.json").read_text())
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
        base_map = fb if line == "F" else hb
        improved = saved = 0
        by_stratum = Counter()
        wins_by_stratum = Counter()
        root_counter = Counter()
        last_counter = Counter()
        for pid in ids:
            b = base_map[pid]
            bsteps, bsha = int(b["after_steps"]), b["program_sha256"]
            blineage = parse_lineage(b["lineage"])
            assert bsteps == len(base_prog[line][pid]) and bsha == digest(base_prog[line][pid])
            assert blineage[-1][1] == bsteps
            prog = out[line][pid]
            asteps, asha = len(prog), digest(prog)
            assert asteps <= bsteps, (line, pid)
            is_imp = asteps < bsteps
            if is_imp:
                nl = blineage + [(STAGE, asteps)]
                improved += 1
                saved += bsteps - asteps
                by_stratum[strata[pid]] += bsteps - asteps
                wins_by_stratum[strata[pid]] += 1
                status, reason = "selected", f"{STAGE} 严格缩短 {bsteps - asteps} 步"
                csteps, csha = asteps, asha
            else:
                assert asha == bsha, (line, pid)
                nl = blineage
                status, reason = "unobservable", "未严格缩短；run.py 只保留胜者，落选候选不可观察"
                csteps, csha = "", ""
            assert all(a[1] > c[1] for a, c in zip(nl, nl[1:]))
            assert nl[-1][1] == asteps
            root_counter[nl[0][0]] += 1
            last_counter[nl[-1][0]] += 1
            rows.append(dict(
                run_id="v17-r09", split="full1000", route=line, arm="R09-long", id=pid,
                stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                input_refs=f"{BASE_ALIAS[line]}:{bsha}",
                seed="", before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps="", candidate_program_sha256="",
                after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                lineage=fmt(blineage), cpu_seconds="", status="base",
                reason="本轮起点（继承 R06 F2 / R07 H4 的来源链）",
            ))
            rows.append(dict(
                run_id="v17-r09", split="full1000", route=line, arm="R09-long", id=pid,
                stratum=strata[pid], stage_order=2, stage_id=STAGE, kind="optimizer",
                input_refs=(f"{BASE_ALIAS[line]}:{bsha}|{STAGE}@experiments/v17-r09-long/"
                            f"{line}3.csv:{asha if is_imp else 'unobservable'}"),
                seed=child_seed(pid),
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps=csteps, candidate_program_sha256=csha,
                after_steps=asteps, program_sha256=asha,
                net_saved=bsteps - asteps, selected=int(is_imp),
                root=nl[0][0], source=(STAGE if is_imp else b["source"]),
                last=nl[-1][0], lineage=fmt(nl), cpu_seconds="",
                status=status, reason=reason,
            ))
        accounting[line] = {
            "base": sum(int(base_map[k]["after_steps"]) for k in ids),
            "after": sum(len(out[line][k]) for k in ids),
            "optimizer_saved": saved, "optimizer_wins": improved,
            "by_stratum": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
            "wins_by_stratum": {g: wins_by_stratum[g] for g in ("independent", "bands", "compact")},
            "roots_after": dict(root_counter.most_common()),
            "last_after": dict(last_counter.most_common()),
        }
        rep = json.loads((RUN / f"{line}3.json").read_text())
        assert rep["optimizer_saved"] == saved and rep["optimizer_wins"] == improved
        cnt = Counter()
        for v in rep["rows"].values():
            for k, val in v.get("stats", {}).items():
                cnt[k] += int(val)
        rec_stats[line] = dict(cnt)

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
    fresh_roots = {parse_lineage(fb[k]["lineage"])[0][0] for k in ids}
    for r in rows:
        if r["route"] == "F":
            assert r["root"] in fresh_roots

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    fscore, hscore = accounting["F"]["after"], accounting["H"]["after"]
    summary = {
        "round": "V17 R09",
        "title": "reconnect-long 千题扩样：F2 134,835→F5，H4 134,503→H5",
        "config": {
            "tool": "research/joint-search/reconnect",
            "binary_sha256": sha(RUN / "tools/reconnect"),
            "manifest": json.loads((RUN / "tools/reconnect.json").read_text()),
            "seed": SEED, "params": PARAMS, "jobs": JOBS,
            "note": "R08 在 E3-dev/E3-check 双批通过的 reconnect-long；F 从 F2、H 从 H4 各自继续，两线隔离。",
        },
        "inputs": {
            "F2": {"path": "submissions/joint-fresh-score-134835.csv",
                   "sha256": base_sha["F"], "score": accounting['F']['base']},
            "H4": {"path": "submissions/joint-hybrid-score-134503.csv",
                   "sha256": base_sha["H"], "score": accounting['H']['base']},
        },
        "outputs": {
            "F": {"path": f"submissions/joint-fresh-score-{fscore}.csv",
                  "source_path": "experiments/v17-r09-long/F3.csv",
                  "sha256": out_sha["F"], "score": fscore,
                  "max_steps": max(len(v) for v in out["F"].values())},
            "H": {"path": f"submissions/joint-hybrid-score-{hscore}.csv",
                  "source_path": "experiments/v17-r09-long/H3.csv",
                  "sha256": out_sha["H"], "score": hscore,
                  "max_steps": max(len(v) for v in out["H"].values())},
        },
        "validation": validation,
        "accounting": accounting,
        "cumulative": {
            "F": {"F0": 137137, "current": fscore,
                  "total_saved": 137137 - fscore, "gap_to_131000": fscore - 131000,
                  "breakdown": {"R04_optimizer": 1807, "R06_optimizer": 495,
                                "R09_optimizer": 137137 - fscore - 2302}},
            "H": {"H0": 136460, "current": hscore,
                  "total_saved": 136460 - hscore, "gap_to_131000": hscore - 131000,
                  "breakdown": {"R04_optimizer": 1334, "R05_fusion": 154,
                                "R06_optimizer": 428, "R07_fusion": 41,
                                "R09_optimizer": 415}},
        },
        "reconnect_stats": rec_stats,
        "timings": {line: parse_time(RUN / f"{line}3.time") for line in ("F", "H")},
        "cross_line_diagnostics": {
            "F_strictly_shorter": len(fwins), "H_strictly_shorter": len(hwins),
            "ties": 1000 - len(fwins) - len(hwins), "envelope_score": envelope,
            "note": "仅诊断；若 F 有独有胜题，R10 可做 F→H 逐题融合。",
        },
        "ledger": {"rows": "docs/reports/v17-r09/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows),
                   "note": "本轮 base=F2/H4（继承 R06/R07 完整来源链），stage=reconnect-long。"},
        "conclusion": (
            f"F2 134,835→{fscore}（−{accounting['F']['optimizer_saved']}，"
            f"{accounting['F']['optimizer_wins']} 题）；"
            f"H4 134,503→{hscore}（−{accounting['H']['optimizer_saved']}，"
            f"{accounting['H']['optimizer_wins']} 题）。"
            f"两线各自千题双回放；F 距 131,000 差 {fscore - 131000}，H 差 {hscore - 131000}。"),
        "next": (
            f"R10：若 F 短于 H（{len(fwins)} 题），将 F5 逐题融合进 H5；"
            "然后再评估下一轮方案（新 seed/新算子/原始分数方向）。"),
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"accounting": accounting, "cumulative": summary["cumulative"],
                      "cross": summary["cross_line_diagnostics"],
                      "timings": summary["timings"], "validation": validation},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
