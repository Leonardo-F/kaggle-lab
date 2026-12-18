#!/usr/bin/env python3
"""V17 R14: full-F long reconnect with seed 604723 (F6=134,032 → F7=133,863).

Reads the R11 F final chain, the R14 output and its Python/BigInt replay
reports, then writes docs/reports/v17-r14/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r14_long.py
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

RUN = ROOT / "experiments/v17-r14-long"
OUT = ROOT / "docs/reports/v17-r14"
R11_ROWS = ROOT / "docs/reports/v17-r11/rows.csv"
F6 = ROOT / "submissions/joint-fresh-score-134032.csv"
F7 = ROOT / "submissions/joint-fresh-score-133863.csv"
HBASE = ROOT / "submissions/joint-hybrid-score-133792.csv"
SEED = 604723
PARAMS = ["2600", "17", "7", "5", "2", "9", "520"]
JOBS = 10
STAGE = "long604723"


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
        b = line.split()
        if len(b) == 2 and b[0] in ("real", "user", "sys"):
            out[b[0]] = float(b[1])
    assert set(out) == {"real", "user", "sys"}, (path, out)
    return out


def main() -> None:
    official = {r["id"]: r for r in read_rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = list(official)
    fbase = read_programs(F6)
    fnew = read_programs(F7)
    hbase = read_programs(HBASE)
    assert list(fbase) == list(fnew) == list(hbase) == ids

    r11 = [r for r in read_rows(R11_ROWS) if r["split"] == "full1000" and r["route"] == "F"]
    fb = {r["id"]: r for r in r11 if r["stage_order"] == "2"}
    assert set(fb) == set(ids)
    for pid in ids:
        assert int(fb[pid]["after_steps"]) == len(fbase[pid])
        assert fb[pid]["program_sha256"] == digest(fbase[pid])

    py = json.loads((RUN / "F7.python.json").read_text())
    bi = json.loads((RUN / "F7.bigint.json").read_text())
    assert py["validated"] == 1000 and bi["validated"] == 1000
    assert all(bi[k] == v for k, v in py.items())
    assert py["puzzles_sha256"] == "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
    assert py["submission_sha256"] == sha(F7)
    recomputed = verify(ROOT / "data/puzzles.csv", F7)
    assert all(py[k] == v for k, v in recomputed.items())
    validation = {"csv_sha256": sha(F7), "score": py["score"],
                  "max_steps": py["max_steps"], "validated": 1000,
                  "python_bigint_equal": True,
                  "simulator_sha256": bi["simulator_sha256"]}

    rows = []
    improved = saved = 0
    by_stratum = Counter()
    wins_by_stratum = Counter()
    root_counter = Counter()
    last_counter = Counter()
    for pid in ids:
        b = fb[pid]
        bsteps, bsha = int(b["after_steps"]), b["program_sha256"]
        blineage = parse_lineage(b["lineage"])
        prog = fnew[pid]
        asteps, asha = len(prog), digest(prog)
        assert asteps <= bsteps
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
            assert asha == bsha
            nl = blineage
            status, reason = "unobservable", "未严格缩短；run.py 只保留胜者，落选候选不可观察"
            csteps, csha = "", ""
        assert all(a[1] > c[1] for a, c in zip(nl, nl[1:]))
        assert nl[-1][1] == asteps
        root_counter[nl[0][0]] += 1
        last_counter[nl[-1][0]] += 1
        rows.append(dict(
            run_id="v17-r14", split="full1000", route="F", arm="R14-long", id=pid,
            stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
            input_refs=f"F6@submissions/joint-fresh-score-134032.csv:{bsha}",
            seed="", before_steps=bsteps, before_program_sha256=bsha,
            candidate_steps="", candidate_program_sha256="",
            after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
            root=blineage[0][0], source=b["source"], last=blineage[-1][0],
            lineage=fmt(blineage), cpu_seconds="", status="base",
            reason="本轮起点（F6 / R11 末态）",
        ))
        rows.append(dict(
            run_id="v17-r14", split="full1000", route="F", arm="R14-long", id=pid,
            stratum=strata[pid], stage_order=2, stage_id=STAGE, kind="optimizer",
            input_refs=(f"F6@submissions/joint-fresh-score-134032.csv:{bsha}|"
                        f"{STAGE}@experiments/v17-r14-long/F7.csv:"
                        f"{asha if is_imp else 'unobservable'}"),
            seed=child_seed(pid),
            before_steps=bsteps, before_program_sha256=bsha,
            candidate_steps=csteps, candidate_program_sha256=csha,
            after_steps=asteps, program_sha256=asha,
            net_saved=bsteps - asteps, selected=int(is_imp),
            root=nl[0][0], source=(STAGE if is_imp else b["source"]),
            last=nl[-1][0], lineage=fmt(nl), cpu_seconds="",
            status=status, reason=reason,
        ))
    accounting = {
        "base": sum(len(fbase[k]) for k in ids),
        "after": sum(len(fnew[k]) for k in ids),
        "optimizer_saved": saved, "optimizer_wins": improved,
        "by_stratum": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
        "wins_by_stratum": {g: wins_by_stratum[g] for g in ("independent", "bands", "compact")},
        "roots_after": dict(root_counter.most_common()),
        "last_after": dict(last_counter.most_common()),
    }
    rep = json.loads((RUN / "F7.json").read_text())
    assert rep["optimizer_saved"] == saved and rep["optimizer_wins"] == improved
    cnt = Counter()
    for v in rep["rows"].values():
        for k, val in v.get("stats", {}).items():
            cnt[k] += int(val)

    by_key = {}
    for r in rows:
        by_key.setdefault(r["id"], []).append(r)
    for pid, rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == [1, 2]
        assert int(rs[0]["after_steps"]) == int(rs[1]["before_steps"])
        assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
        assert int(rs[1]["net_saved"]) == int(rs[1]["before_steps"]) - int(rs[1]["after_steps"])
        assert int(rs[1]["selected"]) == int(int(rs[1]["net_saved"]) > 0)
        assert rs[1]["program_sha256"] == digest(fnew[pid])
        assert int(rs[1]["after_steps"]) == len(fnew[pid])
    assert sum(int(r["net_saved"]) for r in rows) == accounting["base"] - accounting["after"]

    fwins = [k for k in ids if len(fnew[k]) < len(hbase[k])]
    hwins = [k for k in ids if len(hbase[k]) < len(fnew[k])]
    envelope = sum(min(len(fnew[k]), len(hbase[k])) for k in ids)
    fresh_roots = {parse_lineage(fb[k]["lineage"])[0][0] for k in ids}
    for r in rows:
        assert r["root"] in fresh_roots

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    summary = {
        "round": "V17 R14",
        "title": "F6 上 long 配置换 seed 604723 千题扩样：F 134,032→133,863",
        "config": {
            "tool": "research/joint-search/reconnect",
            "binary_sha256": sha(RUN / "tools/reconnect"),
            "manifest": json.loads((RUN / "tools/reconnect.json").read_text()),
            "seed": SEED, "params": PARAMS, "jobs": JOBS,
            "note": "R09 long 配置（2600 17 7 5 2 9 520）换新 seed；F 从 F6 继续，H 不动。",
        },
        "inputs": {
            "F6": {"path": "submissions/joint-fresh-score-134032.csv",
                   "sha256": sha(F6), "score": accounting["base"]},
            "H_before": {"path": "submissions/joint-hybrid-score-133792.csv",
                         "sha256": sha(HBASE), "score": sum(len(v) for v in hbase.values())},
        },
        "outputs": {
            "F": {"path": "submissions/joint-fresh-score-133863.csv",
                  "source_path": "experiments/v17-r14-long/F7.csv",
                  "sha256": sha(F7), "score": accounting["after"],
                  "max_steps": max(len(v) for v in fnew.values())},
        },
        "validation": validation,
        "accounting": accounting,
        "cumulative": {
            "F": {"F0": 137137, "current": accounting["after"],
                  "total_saved": 137137 - accounting["after"],
                  "gap_to_131000": accounting["after"] - 131000,
                  "breakdown": {"R04": 1807, "R06": 495, "R09": 499,
                                "R11": 304, "R14": saved}},
            "H": {"current": 133792, "gap_to_131000": 2792,
                  "total_saved": 2668},
        },
        "reconnect_stats": dict(cnt),
        "timings": parse_time(RUN / "F7.time"),
        "cross_line_diagnostics": {
            "F_strictly_shorter": len(fwins), "H_strictly_shorter": len(hwins),
            "ties": 1000 - len(fwins) - len(hwins), "envelope_score": envelope,
            "note": "仅诊断；R15 可做 F7→H7 逐题融合。",
        },
        "ledger": {"rows": "docs/reports/v17-r14/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows),
                   "note": "本轮 base=F6（继承 R11 F 末态链），stage=long604723。"},
        "conclusion": (
            f"F6 134,032→{accounting['after']}（−{saved}，{improved} 题）；"
            f"F 累计 −{137137 - accounting['after']}；H 仍 133,792。"
            f"距 131,000：F {accounting['after'] - 131000}，H 2,792。"),
        "next": "R15：F7 逐题融合进 H7；之后用 v3-dev/check（真正互斥）筛选下一轮配置。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"accounting": accounting, "timings": summary["timings"],
                      "cross": summary["cross_line_diagnostics"],
                      "validation": validation}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
