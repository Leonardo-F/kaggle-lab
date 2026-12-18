#!/usr/bin/env python3
"""V17 R05: per-puzzle fusion of the independent 135,330 into the hybrid 135,126.

Reads docs/reports/v17-r04/{rows.csv,summary.json}, the R04 output CSVs and
experiments/v17-r05-fusion/fused.csv plus its Python/BigInt replay reports.
Builds the H-route chain H0 -> strongH -> fusion_F and writes
docs/reports/v17-r05/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r05_fusion.py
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

R04 = ROOT / "docs/reports/v17-r04"
RUN = ROOT / "experiments/v17-r05-fusion"
OUT = ROOT / "docs/reports/v17-r05"
BASE_ROWS = ROOT / "docs/reports/joint-search/rows.csv"
H0 = ROOT / "submissions/joint-hybrid-score-136460.csv"
H1 = ROOT / "submissions/joint-hybrid-score-135126.csv"
F1 = ROOT / "submissions/joint-fresh-score-135330.csv"
FUSED = ROOT / "submissions/joint-hybrid-score-134972.csv"
ALIAS_H1 = "H1@submissions/joint-hybrid-score-135126.csv"
ALIAS_F1 = "F1@submissions/joint-fresh-score-135330.csv"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def read_programs(path: Path) -> dict[str, list]:
    with path.open(newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def fmt(lineage: str) -> str:
    return lineage


def parse_lineage(text: str) -> list[tuple[str, int]]:
    return [(t.rsplit("=", 1)[0], int(t.rsplit("=", 1)[1])) for t in text.split(">")]


def main() -> None:
    r04_rows = read_rows(R04 / "rows.csv")
    r04_summary = json.loads((R04 / "summary.json").read_text())
    official = {r["id"]: r for r in read_rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = list(official)
    h0 = read_programs(H0)
    h1 = read_programs(H1)
    f1 = read_programs(F1)
    fused = read_programs(FUSED)
    assert list(h1) == list(f1) == list(fused) == ids

    # Group the R04 rows and verify their final states against the archived CSVs.
    r04_by: dict[tuple[str, str], list[dict]] = {}
    for r in r04_rows:
        r04_by.setdefault((r["route"], r["id"]), []).append(r)
    for (line, pid), rs in r04_by.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        target = f1 if line == "F" else h1
        assert int(rs[-1]["after_steps"]) == len(target[pid]), (line, pid)
        assert rs[-1]["program_sha256"] == digest(target[pid]), (line, pid)

    # New fusion rows: before = H1, candidate = F1, after = per-puzzle min
    # (ties keep H because H1 is the first input).
    fusion_rows = []
    saved = 0
    wins = 0
    by_stratum = Counter()
    root_counter = Counter()
    last_counter = Counter()
    for pid in ids:
        hrs = r04_by[("H", pid)]
        frs = r04_by[("F", pid)]
        h_last = hrs[-1]
        f_last = frs[-1]
        h_steps, h_code, h_lineage = int(h_last["after_steps"]), h_last["program_sha256"], h_last["lineage"]
        f_steps, f_code, f_lineage = int(f_last["after_steps"]), f_last["program_sha256"], f_last["lineage"]
        assert h_steps == len(h1[pid]) and h_code == digest(h1[pid])
        assert f_steps == len(f1[pid]) and f_code == digest(f1[pid])
        a_steps = len(fused[pid])
        a_code = digest(fused[pid])
        selected = int(f_steps < h_steps)
        assert a_steps == min(h_steps, f_steps), (pid, a_steps, h_steps, f_steps)
        assert a_code == (f_code if selected else h_code), (pid, "tie or parent mismatch")
        assert all(x[1] > y[1] for x, y in zip(parse_lineage(h_lineage), parse_lineage(h_lineage)[1:]))
        assert all(x[1] > y[1] for x, y in zip(parse_lineage(f_lineage), parse_lineage(f_lineage)[1:]))
        if selected:
            wins += 1
            saved += h_steps - f_steps
            by_stratum[strata[pid]] += h_steps - f_steps
            new_lineage = f_lineage
            source = "fusion_F"
        else:
            new_lineage = h_lineage
            source = h_last["source"]
        lineage_pairs = parse_lineage(new_lineage)
        assert lineage_pairs[-1][1] == a_steps
        root_counter[lineage_pairs[0][0]] += 1
        last_counter[lineage_pairs[-1][0]] += 1
        fusion_rows.append(dict(
            run_id="v17-r05", split="full1000", route="H", arm="R05-fusion", id=pid,
            stratum=strata[pid], stage_order=3, stage_id="fusion_F", kind="fusion",
            input_refs=f"{ALIAS_H1}:{h_code}|{ALIAS_F1}:{f_code}",
            seed="",
            before_steps=h_steps, before_program_sha256=h_code,
            candidate_steps=f_steps, candidate_program_sha256=f_code,
            after_steps=a_steps, program_sha256=a_code,
            net_saved=h_steps - a_steps, selected=selected,
            root=lineage_pairs[0][0], source=source, last=lineage_pairs[-1][0],
            lineage=new_lineage, cpu_seconds="",
            status="selected" if selected else "inherit",
            reason=(f"F1 候选短 {h_steps - f_steps} 步，逐题融合采用" if selected
                    else "F1 等长或更长，保留 H1（等长取先项）"),
        ))
    assert saved == 154 and wins == 84, (saved, wins)

    # Compose the H-route chain from R04 H rows + fusion rows.
    rows = [r for r in r04_rows if r["route"] == "H"] + fusion_rows
    rows.sort(key=lambda r: (r["id"], int(r["stage_order"])))
    by_key: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        by_key.setdefault((r["route"], r["id"]), []).append(r)
    for (line, pid), rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == [1, 2, 3], (line, pid)
        for a, b in zip(rs, rs[1:]):
            assert int(a["after_steps"]) == int(b["before_steps"]) and a["program_sha256"] == b["before_program_sha256"], (line, pid)
        assert int(rs[-1]["after_steps"]) == len(fused[pid])
        assert rs[-1]["program_sha256"] == digest(fused[pid])
        assert sum(int(r["net_saved"]) for r in rs) == int(rs[0]["before_steps"]) - int(rs[-1]["after_steps"])
        assert str(rs[-1]["lineage"]).split(">")[-1].rsplit("=", 1)[1] == str(rs[-1]["after_steps"])
        assert rs[-1]["root"] == str(rs[-1]["lineage"]).split(">")[0].rsplit("=", 1)[0]

    # Validate the fused output with both replays (reports already on disk).
    py = json.loads((RUN / "fused.python.json").read_text())
    bi = json.loads((RUN / "fused.bigint.json").read_text())
    assert py["validated"] == 1000 and bi["validated"] == 1000
    assert all(bi[k] == v for k, v in py.items())
    assert py["puzzles_sha256"] == "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
    assert py["submission_sha256"] == sha(FUSED)
    validation = {k: py[k] for k in ("score", "max_steps", "validated", "submission_sha256")}
    validation.update(simulator_sha256=bi["simulator_sha256"], python_bigint_equal=True)

    h0_total = sum(int(r["before_steps"]) for r in r04_rows if r["route"] == "H" and r["stage_order"] == "1")
    h1_total = sum(len(h1[k]) for k in ids)
    f1_total = sum(len(f1[k]) for k in ids)
    fused_total = sum(len(fused[k]) for k in ids)
    opt_saved = r04_summary["accounting"]["H"]["optimizer_saved"]
    opt_wins = r04_summary["accounting"]["H"]["optimizer_wins"]
    assert h0_total == 136460 and h1_total == 135126 and f1_total == 135330 and fused_total == 134972
    assert h0_total - h1_total == opt_saved and h1_total - fused_total == 154

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    summary = {
        "round": "V17 R05",
        "title": "独立 135,330 逐题融合进入历史融合 135,126：H0→strongH→fusion_F，得 134,972",
        "inputs": {
            "H0": {"path": "submissions/joint-hybrid-score-136460.csv", "sha256": sha(H0), "score": h0_total},
            "H1": {"path": "submissions/joint-hybrid-score-135126.csv", "sha256": sha(H1), "score": h1_total},
            "F1": {"path": "submissions/joint-fresh-score-135330.csv", "sha256": sha(F1), "score": f1_total},
        },
        "config": {
            "tool": "research/joint-search/run.py --input H1 --input F1 (selection only)",
            "input_order": ["submissions/joint-hybrid-score-135126.csv",
                            "submissions/joint-fresh-score-135330.csv"],
            "tie_rule": "等长保留先项 H1",
            "command": "python research/joint-search/run.py data/puzzles.csv experiments/v17-r05-fusion/fused.csv --input submissions/joint-hybrid-score-135126.csv --input submissions/joint-fresh-score-135330.csv",
        },
        "output": {
            "path": "submissions/joint-hybrid-score-134972.csv",
            "sha256": sha(FUSED), "score": fused_total,
            "max_steps": max(len(fused[k]) for k in ids),
            "validation": validation,
        },
        "accounting": {
            "H": {"base": h0_total, "after_optimizer": h1_total,
                  "optimizer_saved": opt_saved, "optimizer_wins": opt_wins,
                  "fusion_saved": 154, "fusion_wins": wins,
                  "after_fusion": fused_total,
                  "total_saved": h0_total - fused_total,
                  "gap_to_131000": fused_total - 131000,
                  "by_stratum_fusion": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
                  "roots_after": dict(root_counter.most_common()),
                  "last_after": dict(last_counter.most_common())},
            "F": {"base": 137137, "after": f1_total, "optimizer_saved": 1807,
                  "optimizer_wins": 662, "gap_to_131000": f1_total - 131000,
                  "note": "F 路由 R04 保持不变，未导入任何 H 程序。"},
        },
        "cross_line_before_fusion": {
            "F_strictly_shorter": wins, "ties": 1000 - wins - 166,
            "H_strictly_shorter": 166,
        },
        "ledger": {
            "rows": "docs/reports/v17-r05/rows.csv", "rows_sha256": sha(OUT / "rows.csv"),
            "rows_count": len(rows),
            "note": "H 线只：R04 H 行（base→strongH）+ 本轮 fusion_F 行（H1→min(H1,F1)）；"
                    "F 线未变更，其 base→strongF 链见 R04 rows.csv。",
        },
        "conclusion": "H 0 136,460 → strongH 135,126（−1,334，566 题）→ 融合 F1 134,972（−154，84 题）；"
                      "F1 为 135,330（−1,807，662 题）。两线均通过千题 Python+BigInt 双回放。",
        "next": "距 131,000：F 还差 4,330、H 还差 3,972。H 已用尽 F1 的逐题优势；"
                "下一步可对两条新最佳做第二轮独立 seed 的优化（或 E2 B1 全量扩样），"
                "再对新的 F 做逐题融合；原始分数 R 仍只有 E1-dev 24 题基线。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"accounting": summary["accounting"],
                      "validation": summary["output"]["validation"],
                      "rows": len(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
