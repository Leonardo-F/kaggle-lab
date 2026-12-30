#!/usr/bin/env python3
"""Turn V18 P1 dev/check records into the tracked report data.

Writes docs/reports/v18-p1/{summary.json,rows.csv,metrics.csv,cohorts.json}
and copies validation files next to them.  It never edits solver outputs.

Run from ``competitions/santa-2026`` after both batch runs and their Python /
BigInt replays::

    python research/v18-p1/analyze.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "v18-p1"
OUT = ROOT / "docs" / "reports" / "v18-p1"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from algorithms.common import unpack  # noqa: E402
from algorithms.cone_graph import graph  # noqa: E402
from run import digest  # noqa: E402

from run_batch import ARM_CONFIG, stratum_of  # noqa: E402

TEMPLATE = ["run_id", "split", "route", "arm", "id", "stratum", "stage_order",
            "stage_id", "kind", "input_refs", "seed", "before_steps",
            "before_program_sha256", "candidate_steps",
            "candidate_program_sha256", "after_steps", "program_sha256",
            "net_saved", "selected", "root", "source", "last", "lineage",
            "cpu_seconds", "status", "reason"]


def read(path: Path):
    return json.loads(path.read_text())


def sha_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def child_seed(row: dict, cfg: dict) -> int:
    return (cfg["seed"] + int(digest(row["id"])[:8], 16)) & 0xFFFFFFFF


def format_float(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".") if value else "0"


def load_split(split: str):
    cohort_path = EXP / "cohorts" / f"V18-P1-{split}.csv"
    with cohort_path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    A = {r["id"]: r for r in read(EXP / split / f"{split}-A.json")}
    B = {r["id"]: r for r in read(EXP / split / f"{split}-B.json")}
    assert len(rows) == 24 and set(A) == set(B) == {r["id"] for r in rows}
    validations = {}
    for arm in ("A", "B"):
        py = read(EXP / split / f"{split}-{arm}.python.json")
        bi = read(EXP / split / f"{split}-{arm}.bigint.json")
        assert py["puzzles"] == py["validated"] == 24
        assert all(bi[k] == v for k, v in py.items())
        assert py["puzzles_sha256"] == sha_bytes(cohort_path)
        validations[arm] = {"python": py, "bigint": bi}
    return rows, A, B, validations, cohort_path


def hub_usage(row: dict, program: list, hubs: list[int]) -> int:
    if not hubs:
        return 0
    q = unpack(row)
    g, _ = graph(q, program)
    starts = set(q[0])
    targets = set(q[1]) - starts
    reuse = 0
    for target in targets:
        seen = set()
        stack = [target]
        while stack:
            value = stack.pop()
            if value in seen or value in starts:
                continue
            seen.add(value)
            stack.extend(g[value][1:])
        if any(hub in seen for hub in hubs):
            reuse += 1
    return reuse


def build_rows(split: str, rows: list[dict], A: dict, B: dict):
    """Expand each arm/candidate into the roadmap rows template."""
    out = []
    by_id = {}
    for row in rows:
        pid = row["id"]
        stratum = stratum_of(row)
        cfg = ARM_CONFIG[stratum]
        a = A[pid]
        seed = child_seed(row, cfg)
        assert a["status"] == "success"
        assert a["steps"] == len(a["program"])
        a_stage = f"A-{cfg['label']}"
        arow = {
            "run_id": "v18-p1", "split": split, "route": "R", "arm": "A",
            "id": pid, "stratum": stratum, "stage_order": 1, "stage_id": a_stage,
            "kind": "solver", "input_refs": "puzzle", "seed": seed,
            "before_steps": "", "before_program_sha256": "",
            "candidate_steps": a["steps"],
            "candidate_program_sha256": a["program_sha256"],
            "after_steps": a["steps"], "program_sha256": a["program_sha256"],
            "net_saved": 0, "selected": 1,
            "root": cfg["label"], "source": f"{cfg['label']}/{cfg['tool']}",
            "last": f"{cfg['label']}/{cfg['tool']}",
            "lineage": f"{cfg['label']}={a['steps']}",
            "cpu_seconds": format_float(a["cpu_seconds"]),
            "status": "成功",
            "reason": f"A：题面独立构造 {cfg['tool']}，8 次尝试，polish=0，无历史输入",
        }
        out.append(arow)
        by_id[("A", pid)] = [arow]

        b = B[pid]
        assert b["status"] == "success"
        candidates = b["candidate_records"]
        assert candidates and candidates[0]["status"] == "success"
        # The first stage also carries the Bloom shared-basis proposal cost,
        # so the row CPU sum equals the recorded per-puzzle B CPU.
        other_cpu = sum(c["cpu_seconds"] for c in candidates[1:])
        first_cpu = max(0.0, b["cpu_seconds"] - other_cpu)
        kept_steps = None
        kept_sha = None
        kept_source = kept_last = kept_lineage = None
        brows = []
        for i, c in enumerate(candidates):
            stage_order = i + 1
            config = c["config"]
            if config == "no-shared-candidate":
                stage_id = f"B-{cfg['label']}-noshared"
            else:
                stage_id = f"B-{cfg['label']}-{config}"
            hubs = c["hubs"]
            if i == 0:
                before_steps = before_sha = ""
                after = c["steps"]
                net = 0
                selected = 1
                kept_steps, kept_sha = after, c["program_sha256"]
                kept_source = f"{cfg['label']}+shared-hub:{config}" if hubs else f"{cfg['label']}/no-shared-candidate"
                kept_last = stage_id
                kept_lineage = f"{kept_source}={after}"
                if hubs:
                    reason = f"B 候选1：共享枢纽 {hubs} 作为额外目标；{cfg['tool']} 8 次、polish=0"
                else:
                    reason = f"B：无 2–3 目标共享候选，按原构造 {cfg['tool']} 运行"
            else:
                before_steps, before_sha = kept_steps, kept_sha
                after = min(kept_steps, c["steps"])
                selected = int(c["steps"] < kept_steps)
                net = kept_steps - after
                if selected:
                    kept_steps, kept_sha = c["steps"], c["program_sha256"]
                    kept_source = f"{cfg['label']}+shared-hub:{config}"
                    kept_last = stage_id
                    kept_lineage = f"{kept_lineage}>{kept_source}={after}"
                    reason = f"B 候选2：共享枢纽 {hubs} 更短，采用"
                else:
                    reason = f"B 候选2：共享枢纽 {hubs} 不短于候选1（{c['steps']}≥{kept_steps}），保留前项"
            brow = {
                "run_id": "v18-p1", "split": split, "route": "R", "arm": "B",
                "id": pid, "stratum": stratum, "stage_order": stage_order,
                "stage_id": stage_id, "kind": "solver", "input_refs": "puzzle",
                "seed": seed, "before_steps": before_steps,
                "before_program_sha256": before_sha,
                "candidate_steps": c["steps"],
                "candidate_program_sha256": c["program_sha256"],
                "after_steps": after, "program_sha256": kept_sha,
                "net_saved": net, "selected": selected,
                "root": cfg["label"], "source": kept_source,
                "last": kept_last, "lineage": kept_lineage,
                "cpu_seconds": format_float(first_cpu if i == 0 else c["cpu_seconds"]),
                "status": "成功" if c["status"] == "success" else "失败",
                "reason": reason,
            }
            brows.append(brow)
            out.append(brow)
        by_id[("B", pid)] = brows
        # Ledger chain must end at the exported B program.
        assert brows[-1]["after_steps"] == b["steps"]
        assert brows[-1]["program_sha256"] == b["program_sha256"]
        assert sum(int(r["net_saved"]) for r in brows) == brows[0]["candidate_steps"] - b["steps"]
        assert sum(r["cpu_seconds"] == "" for r in brows) == 0
    assert all(by_id[("A", r["id"])][0]["program_sha256"] == A[r["id"]]["program_sha256"] for r in rows)
    return out, by_id


def paired_stats(rows: list[dict], A: dict, B_steps: dict) -> dict:
    net = wins = ties = losses = 0
    for row in rows:
        k = row["id"]
        d = A[k]["steps"] - B_steps[k]
        net += d
        wins += d > 0
        ties += d == 0
        losses += d < 0
    return {"net_A_minus_B": net, "wins": wins, "ties": ties, "losses": losses}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "validation").mkdir(exist_ok=True)
    frozen = read(ROOT / "research" / "v18-p1" / "frozen.json")
    frozen_sha = sha_bytes(ROOT / "research" / "v18-p1" / "frozen.json")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    meta = read(EXP / "cohorts" / "meta.json")

    all_rows = []
    per_split = {}
    metrics_rows = []
    for split in ("dev", "check"):
        rows, A, B, validations, cohort_path = load_split(split)
        out_rows, by_id = build_rows(split, rows, A, B)
        all_rows.extend(out_rows)
        for arm in ("A", "B"):
            for suffix in ("python", "bigint"):
                src = EXP / split / f"{split}-{arm}.{suffix}.json"
                shutil.copyfile(src, OUT / "validation" / f"{split}-{arm}.{suffix}.json")

        a_steps = {r["id"]: A[r["id"]]["steps"] for r in rows}
        b_steps = {r["id"]: B[r["id"]]["steps"] for r in rows}
        b_first = {r["id"]: B[r["id"]]["candidate_records"][0]["steps"] for r in rows}
        ab_min = {r["id"]: min(a_steps[r["id"]], b_steps[r["id"]]) for r in rows}
        stats = {
            "A": {
                "n": 24,
                "steps": sum(a_steps.values()),
                "max_steps": validations["A"]["python"]["max_steps"],
                "submission_sha256": validations["A"]["python"]["submission_sha256"],
                "validated": validations["A"]["python"]["validated"],
                "cpu_seconds": round(sum(A[r["id"]]["cpu_seconds"] for r in rows), 6),
                "wall_seconds": round(sum(A[r["id"]]["wall_seconds"] for r in rows), 6),
                "max_puzzle_cpu_seconds": max(A[r["id"]]["cpu_seconds"] for r in rows),
            },
            "B": {
                "n": 24,
                "steps": sum(b_steps.values()),
                "max_steps": validations["B"]["python"]["max_steps"],
                "submission_sha256": validations["B"]["python"]["submission_sha256"],
                "validated": validations["B"]["python"]["validated"],
                "cpu_seconds": round(sum(B[r["id"]]["cpu_seconds"] for r in rows), 6),
                "wall_seconds": round(sum(B[r["id"]]["wall_seconds"] for r in rows), 6),
                "max_puzzle_cpu_seconds": max(B[r["id"]]["cpu_seconds"] for r in rows),
            },
            "paired": paired_stats(rows, A, b_steps),
            "B_single_first_candidate": paired_stats(rows, A, b_first),
            "A_B_choose_shortest": {
                "steps": sum(ab_min.values()),
                "net_A_minus_min": sum(a_steps.values()) - sum(ab_min.values()),
                "wins": sum(ab_min[r["id"]] < a_steps[r["id"]] for r in rows),
                "note": "diagnostic only; requires both A and B outputs, not the B arm result",
            },
            "by_stratum": {},
            "failures": {"A": [r["id"] for r in rows if A[r["id"]]["status"] != "success"],
                         "B": [r["id"] for r in rows if B[r["id"]]["status"] != "success"]},
        }
        for stratum in ("independent", "bands", "compact"):
            ids = [r["id"] for r in rows if stratum_of(r) == stratum]
            stats["by_stratum"][stratum] = {
                "n": len(ids),
                "A": sum(a_steps[k] for k in ids),
                "B": sum(b_steps[k] for k in ids),
                "net_A_minus_B": sum(a_steps[k] - b_steps[k] for k in ids),
                "wins": sum(b_steps[k] < a_steps[k] for k in ids),
                "losses": sum(b_steps[k] > a_steps[k] for k in ids),
            }
        # Selected-config counts and actual hub reuse.
        cfg_counts = Counter()
        hub_count = 0
        reuse_counts = []
        for row in rows:
            rec = B[row["id"]]
            cfg = rec["selected_config"]
            cfg_counts[cfg] += 1
            hubs = rec["candidate"]["hubs"]
            if hubs:
                hub_count += 1
                reuse_counts.append(hub_usage(row, rec["program"], hubs))
            else:
                reuse_counts.append(0)
        stats["B_selected_config_counts"] = dict(cfg_counts)
        stats["B_hub_constructions"] = hub_count
        stats["B_hub_reuse_histogram"] = dict(sorted(Counter(reuse_counts).items()))
        stats["cpu_efficiency"] = {
            "B_net_per_100_cpu_seconds_vs_A": round(
                stats["paired"]["net_A_minus_B"] / stats["B"]["cpu_seconds"] * 100, 3),
            "A_and_B_net_per_100_cpu_seconds": round(
                stats["paired"]["net_A_minus_B"] / (stats["A"]["cpu_seconds"] + stats["B"]["cpu_seconds"]) * 100, 3),
        }
        # Candidate-cap combination gate (B arm result) and the stricter
        # top1-only single construction result.
        stats["gate"] = {
            "net_ge_6": stats["paired"]["net_A_minus_B"] >= 6,
            "wins_ge_3": stats["paired"]["wins"] >= 3,
            "legal_24": stats["A"]["validated"] == 24 and stats["B"]["validated"] == 24,
            "no_failures": not stats["failures"]["A"] and not stats["failures"]["B"],
        }
        stats["gate"]["pass"] = all(stats["gate"].values())
        stats["gate"]["B_single_top1_pass"] = (
            stats["B_single_first_candidate"]["net_A_minus_B"] >= 6
            and stats["B_single_first_candidate"]["wins"] >= 3
            and stats["gate"]["legal_24"] and stats["gate"]["no_failures"])
        per_split[split] = stats

        for row in rows:
            pid = row["id"]
            b = B[pid]
            hubs = b["candidate"]["hubs"]
            group_sizes = []
            for hub in hubs:
                for item in b["hub_record"]["observed"]:
                    if item["hub"] == hub:
                        group_sizes.append(item["covered_n"])
                        break
            metrics_rows.append({
                "split": split, "id": pid, "stratum": stratum_of(row),
                "A_steps": a_steps[pid], "B_steps": b_steps[pid],
                "A_minus_B": a_steps[pid] - b_steps[pid],
                "outcome": "win" if b_steps[pid] < a_steps[pid] else "tie" if b_steps[pid] == a_steps[pid] else "loss",
                "B_selected_config": b["selected_config"],
                "B_first_steps": b_first[pid],
                "B_hubs": "+".join(map(str, hubs)),
                "B_declared_group_sizes": "+".join(map(str, group_sizes)),
                "B_hub_reuse_targets": hub_usage(row, b["program"], hubs),
                "A_program_sha256": A[pid]["program_sha256"],
                "B_program_sha256": b["program_sha256"],
                "A_cpu_seconds": format_float(A[pid]["cpu_seconds"]),
                "B_cpu_seconds": format_float(b["cpu_seconds"]),
                "A_wall_seconds": format_float(A[pid]["wall_seconds"]),
                "B_wall_seconds": format_float(b["wall_seconds"]),
                "status_A": A[pid]["status"], "status_B": b["status"],
            })

    # Write ledger and per-puzzle metrics.
    with (OUT / "rows.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, TEMPLATE)
        writer.writeheader()
        writer.writerows(all_rows)
    with (OUT / "metrics.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(metrics_rows[0]))
        writer.writeheader()
        writer.writerows(metrics_rows)
    (OUT / "cohorts.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    both_pass = per_split["dev"]["gate"]["pass"] and per_split["check"]["gate"]["pass"]
    summary = {
        "experiment": "V18 P1 shared cross-target decomposition",
        "run_id": "v18-p1",
        "date": "2026-12-20",
        "route": "R: from-puzzle raw construction only",
        "frozen": {
            "pre_registration_commit": commit,
            "frozen_path": "research/v18-p1/frozen.json",
            "frozen_sha256": frozen_sha,
            "created_utc": frozen["created_utc"],
        },
        "data": {"puzzles_sha256": frozen["data"]["puzzles_sha256"]},
        "cohorts": {
            "dev": {"csv_sha256": meta["V18-P1-dev"]["csv_sha256"],
                    "ids_sha256": meta["V18-P1-dev"]["ids_sha256"]},
            "check": {"csv_sha256": meta["V18-P1-check"]["csv_sha256"],
                      "ids_sha256": meta["V18-P1-check"]["ids_sha256"]},
            "selection": frozen["cohorts"]["selection"],
        },
        "raw_config": frozen["raw_config"],
        "shared_hub_config": frozen["shared_hub_config"],
        "budgets": frozen["budgets"],
        "tools": frozen["tools"],
        "bloom": frozen["bloom"],
        "results": per_split,
        "conclusion": {
            "dev_gate_pass": per_split["dev"]["gate"]["pass"],
            "check_gate_pass": per_split["check"]["gate"]["pass"],
            "both_batches_pass_frozen_B_candidate_cap": both_pass,
            "B_single_top1_both_pass": (
                per_split["dev"]["gate"]["B_single_top1_pass"]
                and per_split["check"]["gate"]["B_single_top1_pass"]),
            "status": "candidate-for-expansion (needs separate confirmation); no 1000-puzzle run"
                      if both_pass else "stopped: gate not met",
        },
        "artifacts": {
            "rows": "docs/reports/v18-p1/rows.csv",
            "metrics": "docs/reports/v18-p1/metrics.csv",
            "report": "docs/reports/v18-p1/report.md",
            "validation_dir": "docs/reports/v18-p1/validation/",
        },
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "dev": {k: per_split["dev"][k] for k in ("A", "B", "paired", "B_single_first_candidate",
                                                  "A_B_choose_shortest", "by_stratum", "gate")},
        "check": {k: per_split["check"][k] for k in ("A", "B", "paired", "B_single_first_candidate",
                                                      "A_B_choose_shortest", "by_stratum", "gate")},
        "both": both_pass,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
