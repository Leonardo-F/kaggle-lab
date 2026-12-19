#!/usr/bin/env python3
"""V18 P1: A (per-target raw constructor) vs B (shared-basis forced constructor).

A and B use the same frozen raw constructor (tool, seed, 8 attempts, zero
polish), the same strata, and the same 180 CPU-second cap per arm per batch.
B differs only by first reading frozen Bloom's shared-basis candidate ranking
and appending the top one or two shared hubs as extra required values to a
fresh run of that same raw constructor.  No walk/polish, no history CSV, no
post-export graph rewrite.  Programs are verified against the original puzzle
targets; the extra hub values are allowed extra outputs.

Run from ``competitions/santa-2026``.  All outputs are under ignored
``experiments/`` paths; the tracked report is generated separately.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOINT = ROOT / "research" / "joint-search"
sys.path.insert(0, str(JOINT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run import compute, digest  # noqa: E402
from algorithms.common import replay  # noqa: E402

import shared_hub  # noqa: E402
from cohorts import STRATA, has_band, starts  # noqa: E402

ARM_CONFIG = {
    "independent": {
        "label": "richraw",
        "tool": "refine",
        "seed": 84974,
        "params": ["8", "16", "1", "0", "0.69", "31", "48"],
    },
    "bands": {
        "label": "bands88raw",
        "tool": "bands",
        "seed": 524944,
        "params": ["8", "12", "1", "0", "0.65", "31", "38"],
    },
    "compact": {
        "label": "compactraw",
        "tool": "ladder",
        "seed": 710549,
        "params": ["8", "13", "1", "0", "0.52", "31"],
    },
}
BLOOM_ARGS = list(shared_hub.BLOOM_ARGS)


def sha(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def program_sha(program: list) -> str:
    return digest(program)


def stratum_of(row: dict) -> str:
    return "independent" if starts(row) > 40 else "bands" if has_band(row) else "compact"


def cpu_seconds() -> float:
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + usage.ru_utime + usage.ru_stime


def snapshot() -> tuple[float, float]:
    return cpu_seconds(), time.monotonic()


def run_constructor(row: dict, cfg: dict, binary: Path, timeout: float) -> tuple[list, dict]:
    program, stats = compute(row, None, binary, cfg["seed"], cfg["params"], timeout)
    if program is None:
        raise RuntimeError("empty constructor output")
    replay(row, program)
    return program, stats


def run_A(row: dict, cfg: dict, tools: Path, call_timeout: float) -> dict:
    binary = tools / cfg["tool"]
    t0, w0 = snapshot()
    program, stats = run_constructor(row, cfg, binary, call_timeout)
    cpu, wall = snapshot()
    return {
        "program": program,
        "candidate": {
            "config": "baseline",
            "hubs": [],
            "steps": len(program),
            "program_sha256": program_sha(program),
            "status": "success",
            "stats": stats,
            "cpu_seconds": round(cpu - t0, 6),
            "wall_seconds": round(wall - w0, 6),
        },
        "cpu_seconds": round(cpu - t0, 6),
        "wall_seconds": round(wall - w0, 6),
        "source": cfg["label"],
        "hub_record": None,
    }


def run_B(row: dict, cfg: dict, tools: Path, bloom: Path,
          call_timeout: float, proposal_timeout: float) -> dict:
    binary = tools / cfg["tool"]
    t0, w0 = snapshot()
    proposal = shared_hub.propose(row, bloom=bloom, timeout=proposal_timeout)
    proposal_cpu, proposal_wall = snapshot()
    usable = proposal["usable"][:2]
    if usable:
        configs = [("hub1", usable[:1])]
        if len(usable) >= 2:
            configs.append(("hub1+hub2", usable[:2]))
    else:
        configs = [("no-shared-candidate", [])]

    original_targets = json.loads(row["targets"])
    candidates = []
    candidate_records = []
    for index, (name, hubs) in enumerate(configs, 1):
        c0, cw0 = snapshot()
        record = {
            "config": name,
            "hubs": list(hubs),
            "steps": None,
            "program_sha256": None,
            "status": "pending",
            "stats": None,
            "cpu_seconds": None,
            "wall_seconds": None,
        }
        try:
            context = dict(row)
            if hubs:
                context["targets"] = json.dumps(sorted(set(original_targets) | set(hubs)))
            program, stats = run_constructor(context, cfg, binary, call_timeout)
            replay(row, program)  # original targets, independent of extra hubs
            record.update(
                steps=len(program),
                program_sha256=program_sha(program),
                status="success",
                stats=stats,
            )
            candidates.append((index, name, hubs, program, record))
        except Exception as exc:  # timeout / invalid / scheduler failure are failures
            record.update(status="failed", reason=f"{type(exc).__name__}: {exc}"[:500])
        c1, cw1 = snapshot()
        record["cpu_seconds"] = round(c1 - c0, 6)
        record["wall_seconds"] = round(cw1 - cw0, 6)
        candidate_records.append(record)

    cpu, wall = snapshot()
    success = [item for item in candidates if item[3] is not None]
    if not success:
        return {
            "program": None,
            "candidate": None,
            "candidate_records": candidate_records,
            "cpu_seconds": round(cpu - t0, 6),
            "wall_seconds": round(wall - w0, 6),
            "source": "shared-hub-failed",
            "hub_record": proposal,
            "proposal_cpu_seconds": round(proposal_cpu - t0, 6),
            "proposal_wall_seconds": round(proposal_wall - w0, 6),
            "status": "failed",
        }
    # Frozen tie rule: shortest, earlier config wins ties.
    chosen = min(success, key=lambda z: (len(z[3]), z[0]))
    index, name, hubs, program, chosen_record = chosen
    return {
        "program": program,
        "candidate": chosen_record,
        "candidate_records": candidate_records,
        "selected_config": name,
        "selected_index": index,
        "cpu_seconds": round(cpu - t0, 6),
        "wall_seconds": round(wall - w0, 6),
        "source": cfg["label"] + "+shared-hub:" + name,
        "hub_record": proposal,
        "proposal_cpu_seconds": round(proposal_cpu - t0, 6),
        "proposal_wall_seconds": round(proposal_wall - w0, 6),
        "status": "success",
    }


def write_csv(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "program"])
        for record in records:
            writer.writerow([record["id"], json.dumps(record["program"], separators=(",", ":"))])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", type=Path, required=True, help="24-row cohort CSV")
    parser.add_argument("--split", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tools", type=Path, default=ROOT / "experiments/v18-p1/tools")
    parser.add_argument("--bloom", type=Path, default=shared_hub.BLOOM_BINARY)
    parser.add_argument("--arms", choices=("A", "B", "both"), default="both")
    parser.add_argument("--puzzle-cpu-cap", type=float, default=20.0)
    parser.add_argument("--batch-cpu-cap", type=float, default=180.0)
    parser.add_argument("--call-timeout", type=float, default=25.0)
    parser.add_argument("--proposal-timeout", type=float, default=20.0)
    parser.add_argument("--frozen", type=Path, help="optional frozen config to verify")
    args = parser.parse_args()

    with args.cohort.open(newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 24:
        raise ValueError(f"expected 24 cohort rows, got {len(rows)}")
    ids = [r["id"] for r in rows]
    if len(set(ids)) != 24:
        raise ValueError("duplicate cohort IDs")
    if args.frozen:
        frozen = json.loads(args.frozen.read_text())
        if sha(args.cohort) != frozen["cohorts"][args.split]["csv_sha256"]:
            raise ValueError("cohort CSV hash differs from frozen config")
        expected = frozen["raw_config"]
        for name, cfg in ARM_CONFIG.items():
            if cfg["params"] != expected[name]["params"] or cfg["seed"] != expected[name]["seed"]:
                raise ValueError(f"frozen raw config mismatch: {name}")
        if frozen["shared_hub_config"]["bloom_args"] != BLOOM_ARGS:
            raise ValueError("frozen bloom args mismatch")
        if frozen["shared_hub_config"]["candidate_cap"] != 2:
            raise ValueError("frozen shared-hub candidate cap mismatch")
        for name, cfg in ARM_CONFIG.items():
            if sha(args.tools / cfg["tool"]) != frozen["tools"][cfg["tool"]]["sha256"]:
                raise ValueError(f"tool hash mismatch: {cfg['tool']}")
        if sha(args.bloom) != frozen["bloom"]["sha256"]:
            raise ValueError("bloom binary hash mismatch")

    args.out.mkdir(parents=True, exist_ok=True)
    arms = ["A", "B"] if args.arms == "both" else [args.arms]
    started = time.monotonic()
    records_by_arm: dict[str, dict[str, dict]] = {a: {} for a in arms}
    candidates_by_arm: dict[str, list[dict]] = {a: [] for a in arms}
    used = {a: 0.0 for a in arms}
    wall_used = {a: 0.0 for a in arms}
    order_log = []
    failed = {a: [] for a in arms}

    for index, row in enumerate(rows):
        cfg = ARM_CONFIG[stratum_of(row)]
        arm_order = arms if args.arms != "both" else (["A", "B"] if index % 2 == 0 else ["B", "A"])
        for arm in arm_order:
            tag = f"{index + 1}/24 {row['id']} {arm}"
            print(f"[start] {tag} order={arm_order}", flush=True)
            if used[arm] >= args.batch_cpu_cap:
                failed[arm].append({"id": row["id"], "reason": "batch CPU cap reached"})
                print(f"[stop] {tag} batch CPU cap reached", flush=True)
                continue
            t0, w0 = snapshot()
            if arm == "A":
                result = run_A(row, cfg, args.tools, args.call_timeout)
            else:
                result = run_B(row, cfg, args.tools, args.bloom,
                               args.call_timeout, args.proposal_timeout)
            cpu, wall = snapshot()
            elapsed_cpu = cpu - t0
            elapsed_wall = wall - w0
            used[arm] += elapsed_cpu
            wall_used[arm] += elapsed_wall
            status = result.get("status", "success")
            if result.get("program") is None:
                status = "failed"
            if elapsed_cpu > args.puzzle_cpu_cap:
                status = "failed_cpu_cap"
            rec = {
                "id": row["id"],
                "stratum": stratum_of(row),
                "arm": arm,
                "split": args.split,
                "cohort_index": index,
                "order": arm_order,
                "position": arm_order.index(arm) + 1,
                "status": status,
                "source": result.get("source"),
                "steps": len(result["program"]) if result.get("program") is not None else None,
                "program_sha256": program_sha(result["program"]) if result.get("program") is not None else None,
                "cpu_seconds": round(elapsed_cpu, 6),
                "wall_seconds": round(elapsed_wall, 6),
                "puzzle_cpu_cap": args.puzzle_cpu_cap,
                "candidate": result.get("candidate"),
                "candidate_records": result.get("candidate_records"),
                "hub_record": result.get("hub_record"),
                "proposal_cpu_seconds": result.get("proposal_cpu_seconds"),
                "selected_config": result.get("selected_config"),
                "program": result.get("program"),
            }
            records_by_arm[arm][row["id"]] = rec
            if rec["program"] is not None:
                candidates_by_arm[arm].append(rec)
            else:
                failed[arm].append({"id": row["id"], "reason": result.get("status", "failed")})
            if status == "failed_cpu_cap":
                failed[arm].append({"id": row["id"], "reason": "puzzle CPU cap exceeded"})
            order_log.append({"id": row["id"], "arm": arm, "order": arm_order, "position": arm_order.index(arm) + 1})
            print(f"[done]  {tag} steps={rec['steps']} cpu={rec['cpu_seconds']:.3f}s "
                  f"wall={rec['wall_seconds']:.3f}s source={rec['source']}", flush=True)

    # Finish only if every cohort row has a legal program and no timeout/failure.
    summary = {
        "split": args.split,
        "cohort": str(args.cohort),
        "cohort_sha256": sha(args.cohort),
        "armed": arms,
        "arm_order": order_log,
        "config": {
            "A": {k: {"seed": v["seed"], "params": v["params"], "tool": v["tool"], "label": v["label"]}
                  for k, v in ARM_CONFIG.items()},
            "B": {k: {"seed": v["seed"], "params": v["params"], "tool": v["tool"], "label": v["label"]}
                  for k, v in ARM_CONFIG.items()},
            "B_bloom_args": BLOOM_ARGS,
            "B_candidate_cap": 2,
            "B_candidates": ["top1 hub", "top1+top2 hubs; choose shortest, earlier wins ties"],
        },
        "budgets": {
            "puzzle_cpu_cap": args.puzzle_cpu_cap,
            "batch_cpu_cap_per_arm": args.batch_cpu_cap,
            "call_wall_timeout": args.call_timeout,
            "proposal_wall_timeout": args.proposal_timeout,
        },
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
        },
        "tools": {
            cfg["tool"]: {"path": str(args.tools / cfg["tool"]), "sha256": sha(args.tools / cfg["tool"])}
            for cfg in ARM_CONFIG.values()
        },
        "bloom": {"path": str(args.bloom), "sha256": sha(args.bloom), "args": BLOOM_ARGS},
        "arms": {},
    }
    for arm in arms:
        recs = [records_by_arm[arm][r["id"]] for r in rows if r["id"] in records_by_arm[arm]]
        success = [r for r in recs if r["status"] == "success" and r["steps"] is not None]
        per_stratum = {}
        for stratum in STRATA:
            subset = [r for r in success if r["stratum"] == stratum]
            per_stratum[stratum] = {
                "n": len(subset),
                "steps": sum(r["steps"] for r in subset),
            }
        summary["arms"][arm] = {
            "n": len(recs),
            "valid": len(success),
            "steps": sum(r["steps"] for r in success) if len(success) == len(rows) else None,
            "cpu_seconds": round(sum(r["cpu_seconds"] for r in recs), 6),
            "wall_seconds": round(sum(r["wall_seconds"] for r in recs), 6),
            "by_stratum": per_stratum,
            "failed": failed[arm],
            "source_counts": {},
        }
        counts = {}
        for r in success:
            label = r["source"] or "unknown"
            counts[label] = counts.get(label, 0) + 1
        summary["arms"][arm]["source_counts"] = counts

    # Write all candidate records (including non-selected B configs) for audits.
    (args.out / "candidate_records.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                for arm in arms for r in records_by_arm[arm].values())
    )
    for arm in arms:
        rows_arm = [records_by_arm[arm][r["id"]] for r in rows if r["id"] in records_by_arm[arm]]
        if len(rows_arm) == len(rows) and all(r["program"] is not None for r in rows_arm):
            write_csv(args.out / f"{args.split}-{arm}.csv", rows_arm)
        (args.out / f"{args.split}-{arm}.json").write_text(
            json.dumps(rows_arm, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    (args.out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"split": args.split, "arms": summary["arms"]}, ensure_ascii=False, indent=2), flush=True)
    print(f"wall total {time.monotonic() - started:.1f}s", flush=True)


if __name__ == "__main__":
    main()
