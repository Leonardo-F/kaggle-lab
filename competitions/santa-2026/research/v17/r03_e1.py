#!/usr/bin/env python3
"""V17 R03 (E1): verify and publish the E1-dev raw-score ledger.

Reads the ignored scout artifacts under experiments/v17-e1-scout/ and writes
docs/reports/v17-r03/{rows.csv,summary.json,scout-RESULT.md}. The scout rows
already use the roadmap row template; this script re-reads the merged CSVs and
checks every chain before copying them into the tracked report directory.
Run from competitions/santa-2026: python research/v17/r03_e1.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest  # noqa: E402

SRC = ROOT / "experiments/v17-e1-scout"
OUT = ROOT / "docs/reports/v17-r03"
TEMPLATE = ["run_id", "split", "route", "arm", "id", "stratum", "stage_order", "stage_id",
            "kind", "input_refs", "seed", "before_steps", "before_program_sha256",
            "candidate_steps", "candidate_program_sha256", "after_steps", "program_sha256",
            "net_saved", "selected", "root", "source", "last", "lineage", "cpu_seconds",
            "status", "reason"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_programs(path: Path) -> dict[str, list]:
    with path.open(newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def main() -> None:
    with (SRC / "rows.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == TEMPLATE, reader.fieldnames
        rows = list(reader)
    # Normalise root to the lineage's first token (the scout wrote the
    # secondary arm's root on 9 selected B rows; root must be the original
    # construction).  Keep the rest of the row bytes unchanged.
    fixed_roots = 0
    for r in rows:
        root = r["lineage"].split(">")[0].rsplit("=", 1)[0]
        if r["root"] != root:
            r["root"] = root
            fixed_roots += 1
    merged = {"A": read_programs(SRC / "A-merged.csv"),
              "B": read_programs(SRC / "B-merged.csv"),
              "B0": read_programs(SRC / "B0-merged.csv")}
    ids = list(merged["A"])
    assert len(ids) == 24 and list(merged["B"]) == ids and list(merged["B0"]) == ids
    summary = json.loads((SRC / "summary.json").read_text())
    validation = json.loads((SRC / "validation.json").read_text())
    assert all(validation[a]["common"]["validated"] == 24 for a in ("A", "B", "B0"))
    assert validation["A"]["common"]["submission_sha256"] == sha(SRC / "A-merged.csv")
    assert validation["B"]["common"]["submission_sha256"] == sha(SRC / "B-merged.csv")
    assert validation["B0"]["common"]["submission_sha256"] == sha(SRC / "B0-merged.csv")
    assert all(validation[a]["common"]["puzzles_sha256"] == (
        "ca79425bd7ba88a7886bb3b8a45431b9e00f7129a839f2d22ccc8315e5a3bb4d")
        for a in ("A", "B", "B0"))

    # Per-arm chains must end at the merged program and account for its delta.
    by_arm: dict[str, dict[str, list[dict]]] = {}
    for r in rows:
        by_arm.setdefault(r["arm"], {}).setdefault(r["id"], []).append(r)
    assert set(by_arm) == {"A", "B"}
    for arm, by_id in by_arm.items():
        assert set(by_id) == set(ids), arm
        target = merged[arm]
        for pid, rs in by_id.items():
            rs.sort(key=lambda r: int(r["stage_order"]))
            assert len({int(r["stage_order"]) for r in rs}) == len(rs)
            prev_after = None
            prev_sha = None
            for r in rs:
                after = int(r["after_steps"])
                cand = int(r["candidate_steps"]) if r["candidate_steps"] else None
                if prev_after is None:
                    # R arm starts from no program: before is blank.
                    assert int(r["net_saved"]) == 0
                    assert not r["before_steps"] and not r["before_program_sha256"]
                    assert int(r["selected"]) == 1 and after == cand
                else:
                    assert int(r["before_steps"]) == prev_after
                    assert r["before_program_sha256"] == prev_sha
                    assert int(r["net_saved"]) == prev_after - after
                    assert int(r["selected"]) == int(after < prev_after)
                    if int(r["selected"]):
                        assert after == cand
                        assert r["program_sha256"] == r["candidate_program_sha256"]
                    else:
                        assert after == prev_after and r["program_sha256"] == prev_sha
                prev_after, prev_sha = after, r["program_sha256"]
            assert prev_after == len(target[pid]), (arm, pid)
            assert rs[-1]["program_sha256"] == digest(target[pid]), (arm, pid)
            lineage = rs[-1]["lineage"].split(">")
            assert lineage[-1].rsplit("=", 1)[1] == str(prev_after)

    totals = {arm: sum(len(p) for p in merged[arm].values()) for arm in merged}
    assert totals == {"A": 4105, "B": 4111, "B0": 4129}, totals
    assert totals["A"] == summary["overall"]["A"]
    assert totals["B"] == summary["overall"]["B"]
    assert totals["B0"] == summary["B0"]["overall"]["B"]
    a_net = sum(int(r["net_saved"]) for r in rows if r["arm"] == "A")
    b_net = sum(int(r["net_saved"]) for r in rows if r["arm"] == "B")
    # B's rows start from its 4-attempt primary arms (4138), so their sum is the
    # secondary-arm increment 27 = 4138-4111. B0's diagnostic increment is 9.
    assert a_net == 0 and b_net == 4138 - 4111 == 27, (a_net, b_net)
    assert summary["overall"]["sum_A_minus_min"] == 14

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TEMPLATE, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    scout_result = (SRC / "RESULT.md").read_text()
    # Correct a scout report typo: B's secondary-arm net is 27 (4138->4111);
    # 9 (4138->4129) is the B0 diagnostic arm.
    scout_result = scout_result.replace(
        "B 的 `net_saved` 合计 9 = 4138→4129 的副臂获益",
        "B 的 `net_saved` 合计 27 = 4138→4111 的副臂获益（B0 诊断臂为 4138→4129，+9）")
    scout_result = scout_result.replace(
        "B `Σnet_saved = 9`（4138→4129）",
        "B `Σnet_saved = 27`（4138→4111；B0 为 4138→4129，+9）")
    scout_result = scout_result.replace(
        "所有 `run.py` 调用不含 `--input`；9 个臂的 `raw/*.json`",
        "所有 `run.py` 调用不含 `--input`；11 个 run（9 个正式 A/B 臂 + 2 个 B0 诊断 run）的 `raw/*.json`")
    scout_result = scout_result.replace(
        "- **受益**（7 题，全部由副臂 ladder44raw 贡献）：",
        "- **受益**（7 题，全部由副臂贡献：6 题来自 ladder44raw，1 题 scored_0504 来自 bands 的 ladder(710549)/compactraw）：")
    scout_result = scout_result.replace(
        "`raw/`（9 个臂 CSV+JSON+work）、`logs/`（9 份日志与耗时）",
        "`raw/`（11 个 run CSV+JSON+work）、`logs/`（11 份日志与耗时）")
    scout_result = scout_result.replace(
        "正式 B（4+4 组合，副臂 ladder44raw）",
        "正式 B（4+4 组合，副臂 ladder44raw / bands ladder710549）")
    (OUT / "scout-RESULT.md").write_text(scout_result)

    report = {
        "round": "V17 R03 (E1)",
        "title": "E1-dev：原始分数 R 基线 A（8 次构造、零 polish）与等尝试 4+4 组合 B",
        "experiment_run_id": "v17-e1-scout",
        "cohort": {"file": "experiments/roadmap-cohorts-v1/E1-dev.csv",
                   "sha256": summary["cohort_sha256"], "n": 24,
                   "groups": "independent/bands/compact = 8/8/8"},
        "inputs": "只读题面；所有臂 fingerprint.inputs=[]，pre_search=null，无历史/融合输入",
        "configs": {
            "A": {
                "independent": "refine seed 84974 params 8 16 1 0 0.69 31 48 (richraw)",
                "bands": "bands seed 524944 params 8 12 1 0 0.65 31 38 (bands88raw)",
                "compact": "ladder seed 710549 params 8 13 1 0 0.52 31 (compactraw)",
            },
            "B": "每题 4 次主构造器 + 4 次 ladder44raw（seed 878758 params 4 9 1 0 0.57 31）"
                 "；bands 副臂用 ladder(710549) 4 13 1 0 0.52 31",
            "B0": "latent productraw 副臂诊断；coverage 早退导致部分题不足 8 次，非等预算，仅诊断",
        },
        "validation": validation,
        "results": {
            "A": {"steps": 4105, "max_steps": 298,
                  "sha256": validation["A"]["common"]["submission_sha256"]},
            "B": {"steps": 4111, "max_steps": 298,
                  "sha256": validation["B"]["common"]["submission_sha256"]},
            "B0": {"steps": 4129, "max_steps": 298,
                   "sha256": validation["B0"]["common"]["submission_sha256"]},
        },
        "overall": summary["overall"],
        "by_group": summary["by_group"],
        "B0_overall": summary["B0"]["overall"],
        "cost": summary["cost"],
        "gate": summary["gate"],
        "ledger": {
            "rows": "docs/reports/v17-r03/rows.csv",
            "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows),
            "note": "行内容来自 E1 scout，run_id=v17-e1-scout 对应 V17 R03；"
                    "A 行 net_saved=0；B 的 net_saved 和=27 是副臂对 4 次主臂的追加净省"
                    "（4138→4111），不是 B 相对 A 的 −6；相对 A 的配对差单列为 Σ(A−B)=−6。"
                    "B0 未入逐题表（非等预算诊断，仅摘要）。",
            "normalised_root_rows": fixed_roots,
        },
        "conclusion": "E1 开发门槛未通过：Σ(A−B)=−6 < 6（B 多 6 步），虽改善 7 题≥3。"
                      "停止，不跑 E1-check，不做导出后优化，不扩样。",
        "next": "若再做 E1，需要新假设：不削主臂预算的 16+16 组合，或只在 compact 分层做"
                "ladder44raw 互补性验证（新题）；相同 4+4 配置不再重试。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"totals": totals, "gate": summary["gate"],
                      "overall": summary["overall"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
