#!/usr/bin/env python3
"""V17 R28: per-puzzle fusion of the independent F13 (133,477) into hybrid H13 (133,405).

Reads docs/reports/v17-r20/rows.csv (H chain), docs/reports/v17-r21/rows.csv
(F13 source) and experiments/v17-r28-fusion/fused.csv plus its Python/BigInt
replay reports.  Builds the H-route chain (H4 -> reconnect-long -> H13) plus
fusion_F13 and writes docs/reports/v17-r28/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r22_fusion.py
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
from run import digest  # noqa: E402
from inputs import starts, has_band  # noqa: E402

R26 = ROOT / "docs/reports/v17-r26"
R27 = ROOT / "docs/reports/v17-r27"
RUN = ROOT / "experiments/v17-r28-fusion"
OUT = ROOT / "docs/reports/v17-r28"
H13 = ROOT / "submissions/joint-hybrid-score-133261.csv"
F13 = ROOT / "submissions/joint-fresh-score-133345.csv"
FUSED = ROOT / "submissions/joint-hybrid-score-133204.csv"
ALIAS_H13 = "H13@submissions/joint-hybrid-score-133261.csv"
ALIAS_F13 = "F13@submissions/joint-fresh-score-133345.csv"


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


def main() -> None:
    r20_rows = read_rows(R26 / "rows.csv")
    r21_rows = [r for r in read_rows(R27 / "rows.csv") if r["split"] == "full1000"]
    r20_rows_all = ([r for r in r20_rows if r["route"] == "H"] +
                [r for r in r21_rows if r["route"] == "F"])
    official = {r["id"]: r for r in read_rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = list(official)
    h3 = read_programs(H13)
    f2 = read_programs(F13)
    fused = read_programs(FUSED)
    assert list(h3) == list(f2) == list(fused) == ids

    r06_by: dict[tuple[str, str], list[dict]] = {}
    for r in r20_rows_all:
        r06_by.setdefault((r["route"], r["id"]), []).append(r)
    for (line, pid), rs in r06_by.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        target = f2 if line == "F" else h3
        assert int(rs[-1]["after_steps"]) == len(target[pid]), (line, pid)
        assert rs[-1]["program_sha256"] == digest(target[pid]), (line, pid)

    fusion_rows = []
    saved = wins = 0
    by_stratum = Counter()
    root_counter = Counter()
    last_counter = Counter()
    for pid in ids:
        h_last = sorted(r06_by[("H", pid)], key=lambda r: int(r["stage_order"]))[-1]
        f_last = sorted(r06_by[("F", pid)], key=lambda r: int(r["stage_order"]))[-1]
        h_steps, h_code, h_lineage = int(h_last["after_steps"]), h_last["program_sha256"], h_last["lineage"]
        f_steps, f_code, f_lineage = int(f_last["after_steps"]), f_last["program_sha256"], f_last["lineage"]
        assert h_steps == len(h3[pid]) and h_code == digest(h3[pid])
        assert f_steps == len(f2[pid]) and f_code == digest(f2[pid])
        a_steps, a_code = len(fused[pid]), digest(fused[pid])
        selected = int(f_steps < h_steps)
        assert a_steps == min(h_steps, f_steps), (pid, a_steps, h_steps, f_steps)
        assert a_code == (f_code if selected else h_code), (pid, "tie or parent mismatch")
        if selected:
            wins += 1
            saved += h_steps - f_steps
            by_stratum[strata[pid]] += h_steps - f_steps
            new_lineage, source = f_lineage, "fusion_F13"
        else:
            new_lineage, source = h_lineage, h_last["source"]
        lp = parse_lineage(new_lineage)
        assert lp[-1][1] == a_steps
        assert all(x[1] > y[1] for x, y in zip(lp, lp[1:]))
        root_counter[lp[0][0]] += 1
        last_counter[lp[-1][0]] += 1
        fusion_rows.append(dict(
            run_id="v17-r28", split="full1000", route="H", arm="R28-fusion", id=pid,
            stratum=strata[pid], stage_order=11, stage_id="fusion_F13", kind="fusion",
            input_refs=f"{ALIAS_H13}:{h_code}|{ALIAS_F13}:{f_code}",
            seed="",
            before_steps=h_steps, before_program_sha256=h_code,
            candidate_steps=f_steps, candidate_program_sha256=f_code,
            after_steps=a_steps, program_sha256=a_code,
            net_saved=h_steps - a_steps, selected=selected,
            root=lp[0][0], source=source, last=lp[-1][0], lineage=new_lineage,
            cpu_seconds="", status="selected" if selected else "inherit",
            reason=(f"F13 候选短 {h_steps - f_steps} 步，逐题融合采用" if selected
                    else "F13 等长或更长，保留 H13（等长取先项）"),
        ))
    assert saved == 57 and wins == 42, (saved, wins)

    rows = [r for r in r20_rows_all if r["route"] == "H"] + fusion_rows
    rows.sort(key=lambda r: (r["id"], int(r["stage_order"])))
    by_key: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        by_key.setdefault((r["route"], r["id"]), []).append(r)
    for (line, pid), rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], (line, pid)
        for a, b in zip(rs, rs[1:]):
            assert int(a["after_steps"]) == int(b["before_steps"])
            assert a["program_sha256"] == b["before_program_sha256"]
        assert int(rs[-1]["after_steps"]) == len(fused[pid])
        assert rs[-1]["program_sha256"] == digest(fused[pid])
        assert sum(int(r["net_saved"]) for r in rs) == int(rs[0]["before_steps"]) - int(rs[-1]["after_steps"])
        assert str(rs[-1]["lineage"]).split(">")[-1].rsplit("=", 1)[1] == str(rs[-1]["after_steps"])
        assert rs[-1]["root"] == str(rs[-1]["lineage"]).split(">")[0].rsplit("=", 1)[0]

    py = json.loads((RUN / "fused.python.json").read_text())
    bi = json.loads((RUN / "fused.bigint.json").read_text())
    assert py["validated"] == 1000 and bi["validated"] == 1000
    assert all(bi[k] == v for k, v in py.items())
    assert py["puzzles_sha256"] == "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
    assert py["submission_sha256"] == sha(FUSED)
    validation = {k: py[k] for k in ("score", "max_steps", "validated", "submission_sha256")}
    validation.update(simulator_sha256=bi["simulator_sha256"], python_bigint_equal=True)

    h5_total = sum(len(h3[k]) for k in ids)
    f5_total = sum(len(f2[k]) for k in ids)
    fused_total = sum(len(fused[k]) for k in ids)
    assert h5_total == 133261 and f5_total == 133345 and fused_total == 133204

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    summary = {
        "round": "V17 R28",
        "title": "独立 133,345 逐题融合进入历史融合 133,261：H0→…→H13→fusion_F13，得 133,204",
        "inputs": {
            "H13": {"path": "submissions/joint-hybrid-score-133261.csv", "sha256": sha(H13), "score": h5_total},
            "F13": {"path": "submissions/joint-fresh-score-133345.csv", "sha256": sha(F13), "score": f5_total},
        },
        "config": {
            "tool": "research/joint-search/run.py --input H13 --input F13 (selection only)",
            "input_order": ["submissions/joint-hybrid-score-133261.csv",
                            "submissions/joint-fresh-score-133345.csv"],
            "tie_rule": "等长保留先项 H13",
            "command": "python research/joint-search/run.py data/puzzles.csv experiments/v17-r28-fusion/fused.csv --input submissions/joint-hybrid-score-133261.csv --input submissions/joint-fresh-score-133345.csv",
        },
        "output": {
            "path": "submissions/joint-hybrid-score-133204.csv",
            "sha256": sha(FUSED), "score": fused_total,
            "max_steps": max(len(fused[k]) for k in ids),
            "validation": validation,
        },
        "accounting": {
            "H": {"base": h5_total, "after_optimizer": h5_total,
                  "fusion_saved": 57, "fusion_wins": wins,
                  "after_fusion": fused_total,
                  "by_stratum_fusion": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
                  "roots_after": dict(root_counter.most_common()),
                  "last_after": dict(last_counter.most_common()),
                  "total_from_H0": 136460 - fused_total,
                  "cumulative_breakdown": {
                      "R04_optimizer": 1334, "R05_fusion": 154,
                      "R06_optimizer": 428, "R07_fusion": 41,
                      "R09_optimizer": 415, "R10_fusion": 49,
                      "R12_fusion": 247, "R15_fusion": 148,
                      "R18_fusion": 181, "R20_fusion": 58, "R22_fusion": 84,
                      "R24_fusion": 26, "R26_fusion": 34, "R28_fusion": 57,
                  },
                  "gap_to_131000": fused_total - 131000},
            "F": {"base": 137137, "after": f5_total, "optimizer_saved": 137137 - f5_total,
                  "gap_to_131000": f5_total - 131000,
                  "note": "F 路由 R04、R06、R09、R11、R14、R17、R19、R21、R23、R25、R27 十一轮优化至 133,345；未导入 H 程序。"},
        },
        "cross_line_before_fusion": {
            "F_strictly_shorter": wins, "ties": 1000 - wins - 76, "H_strictly_shorter": 76,
        },
        "ledger": {
            "rows": "docs/reports/v17-r28/rows.csv", "rows_sha256": sha(OUT / "rows.csv"),
            "rows_count": len(rows),
            "note": "H 线：R26 H 行（H0→…→H13，前十阶段链）+ 本轮 fusion_F13（H13→min(H13,F13)）；"
                    "F 线未变更，其 R04+R06+R09+R11+R14+R17+R19+R21+R23+R25+R27 链见 docs/reports/v17-r04|r06|r09|r11|r14|r17|r19|r21|r23|r25|r27/rows.csv。",
        },
        "conclusion": "H 133,261 → 133,204（−57，42 题）；F 133,345。R04→R28 累计：F 137,137→133,345（−3,792），"
                      "H 136,460→133,204（−3,256）。距 131,000：F 差 2,345，H 差 2,204。两线均千题双回放。",
        "next": "下一轮：收益已衰减；考虑新的 kernel 变体筛选或收尾。F 距 131,000 差 2,345。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"accounting": summary["accounting"],
                      "validation": validation, "rows": len(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
