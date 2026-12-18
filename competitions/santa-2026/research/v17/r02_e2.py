#!/usr/bin/env python3
"""V17 R02 (E2): rebuild the dev/check per-puzzle ledger from scout outputs.

Reads experiments/v17-r02-scout/ (ignored) and the committed archive provenance
table; writes docs/reports/v17-r02/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r02_e2.py
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest  # noqa: E402
from inputs import starts, has_band  # noqa: E402

DEV = ROOT / "experiments/v17-r02-scout"
CHECK = DEV / "e2-check"
OUT = ROOT / "docs/reports/v17-r02"
BASE_ROWS = ROOT / "docs/reports/joint-search/rows.csv"
F0 = ROOT / "submissions/joint-fresh-score-137137.csv"
H0 = ROOT / "submissions/joint-hybrid-score-136460.csv"
COHORT_DIR = ROOT / "experiments/roadmap-cohorts-v1"

A = dict(seed=853227, params=["450", "9", "7", "3", "1", "5", "135"])
B1 = [dict(seed=853227, params=["225", "9", "7", "3", "1", "5", "135"]),
      dict(seed=853228, params=["225", "9", "7", "3", "1", "5", "135"])]
B2 = dict(seed=604717, params=["450", "12", "7", "4", "2", "7", "310"])

# (stage_id, filename, seed, params) in chronological order per arm.
RUNS = {
    "dev": {
        "F": {
            "A": [("A", "F-A.csv", 853227, A["params"])],
            "B1": [("B1-p1", "F-B1-pass1.csv", 853227, B1[0]["params"]),
                   ("B1-p2", "F-B1.csv", 853228, B1[1]["params"])],
            "B2": [("B2", "F-B2.csv", 604717, B2["params"])],
        },
        "H": {
            "A": [("A", "H-A.csv", 853227, A["params"])],
            "B1": [("B1-p1", "H-B1-pass1.csv", 853227, B1[0]["params"]),
                   ("B1-p2", "H-B1.csv", 853228, B1[1]["params"])],
            "B2": [("B2", "H-B2.csv", 604717, B2["params"])],
        },
    },
    "check": {
        "F": {
            "A": [("A", "check-F-A.csv", 853227, A["params"])],
            "B1": [("B1-p1", "check-F-B1-pass1.csv", 853227, B1[0]["params"]),
                   ("B1-p2", "check-F-B1.csv", 853228, B1[1]["params"])],
        },
    },
}


def sha_file(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_programs(path: Path) -> dict[str, list]:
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


def child_seed(seed: int, pid: str) -> int:
    return (seed + int(digest(pid)[:8], 16)) & 0xFFFFFFFF


def main() -> None:
    base_rows = read_rows(BASE_ROWS)
    official = read_rows(ROOT / "data/puzzles.csv")
    strata_all = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
                  for k, r in official.items()}
    start = {"F": read_programs(F0), "H": read_programs(H0)}
    start_sha = {"F": sha_file(F0), "H": sha_file(H0)}
    rows_sha = sha_file(BASE_ROWS)
    f0_alias = "F0@submissions/joint-fresh-score-137137.csv"
    h0_alias = "H0@submissions/joint-hybrid-score-136460.csv"

    # Cache all programs and validation records for every referenced output.
    all_paths: dict[str, Path] = {}
    for split, lines in RUNS.items():
        base_dir = DEV if split == "dev" else CHECK
        for line, arms in lines.items():
            for arm, passes in arms.items():
                for _, name, _, _ in passes:
                    all_paths[name] = base_dir / name
    programs = {name: read_programs(path.with_suffix(".csv"))
                for name, path in all_paths.items()}
    hashes = {name: sha_file(path.with_suffix(".csv")) for name, path in all_paths.items()}

    validation: dict[str, dict] = {}
    for name, path in all_paths.items():
        py = json.loads(path.with_suffix(".python.json").read_text())
        bi = json.loads(path.with_suffix(".bigint.json").read_text())
        assert py["validated"] == 1000 and bi["validated"] == 1000, name
        assert py["puzzles"] == 1000 and bi["puzzles"] == 1000, name
        assert all(bi[k] == v for k, v in py.items()), name
        assert py["puzzles_sha256"] == (
            "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428")
        assert py["submission_sha256"] == hashes[name], name
        validation[name] = {
            "csv_sha256": hashes[name], "score": py["score"], "max_steps": py["max_steps"],
            "validated": py["validated"], "python_bigint_equal": True,
            "simulator_sha256": bi["simulator_sha256"],
        }

    # Every id outside the cohort must be byte-identical to the start program.
    for split, lines in RUNS.items():
        ids = (COHORT_DIR / f"E2-{split}.ids").read_text().split()
        assert len(ids) == len(set(ids)) == 24
        cohort = set(ids)
        for line, arms in lines.items():
            for arm, passes in arms.items():
                for _, name, _, _ in passes:
                    prog = programs[name]
                    assert list(prog) == list(start[line]), (name, "order")
                    for k in start[line]:
                        if k not in cohort:
                            assert digest(prog[k]) == digest(start[line][k]), (name, k, "leak")
                    for k in ids:
                        assert len(prog[k]) <= len(start[line][k]), (name, k, "regression")

    fields = ["run_id", "split", "route", "arm", "id", "stratum", "stage_order", "stage_id",
              "kind", "input_refs", "seed", "before_steps", "before_program_sha256",
              "candidate_steps", "candidate_program_sha256", "after_steps", "program_sha256",
              "net_saved", "selected", "root", "source", "last", "lineage", "cpu_seconds",
              "status", "reason"]
    out_rows: list[dict[str, object]] = []
    # state[split][line][arm][id] = (steps, sha, lineage, source, file)
    states: dict[str, dict[str, dict[str, dict[str, tuple]]]] = {}

    for split, lines in RUNS.items():
        base_dir = DEV if split == "dev" else CHECK
        ids = (COHORT_DIR / f"E2-{split}.ids").read_text().split()
        states[split] = {}
        for line, arms in lines.items():
            states[split][line] = {}
            base_alias = f0_alias if line == "F" else h0_alias
            base_file = base_alias
            for arm, passes in arms.items():
                states[split][line][arm] = {}
                for pid in ids:
                    b = base_rows[pid]
                    if line == "F":
                        steps, code = int(b["fresh_steps"]), b["fresh_program_sha256"]
                        lineage, source = parse_lineage(b["fresh_lineage"]), "fresh-archive"
                        assert lineage[0][0] == b["fresh_root"] and lineage[-1][0] == b["fresh_last"]
                    else:
                        steps, code = int(b["best_steps"]), b["best_program_sha256"]
                        lineage, source = parse_lineage(b["best_lineage"]), "hybrid-archive"
                        assert lineage[0][0] == b["best_root"] and lineage[-1][0] == b["best_last"]
                    state = (steps, code, lineage, source, base_file)
                    step_order = 1
                    out_rows.append(dict(
                        run_id="v17-r02", split=split, route=line, arm=arm, id=pid,
                        stratum=strata_all[pid], stage_order=step_order, stage_id="base",
                        kind="base",
                        input_refs=(f"{base_alias}:{start_sha[line]}|"
                                    f"rows@docs/reports/joint-search/rows.csv:{rows_sha}"),
                        seed="", before_steps=steps, before_program_sha256=code,
                        candidate_steps="", candidate_program_sha256="",
                        after_steps=steps, program_sha256=code, net_saved=0, selected=0,
                        root=lineage[0][0], source=source, last=lineage[-1][0],
                        lineage=fmt_lineage(lineage), cpu_seconds="", status="base",
                        reason="接续起点",
                    ))
                    for stage_id, name, seed, params in passes:
                        step_order += 1
                        path = base_dir / name
                        prog = programs[name][pid]
                        c_steps, c_sha = len(prog), digest(prog)
                        assert c_sha != "" and c_steps > 0
                        in_cohort = pid in set(ids)
                        actual_seed = child_seed(seed, pid)
                        cand_file = f"{stage_id}@experiments/v17-r02-scout/{'' if split == 'dev' else 'e2-check/'}{name}.csv"
                        refs = f"{state[4]}:{state[1]}|{cand_file}:{hashes[name]}"
                        if c_steps < state[0]:
                            new_lineage = state[2] + ((stage_id, c_steps),)
                            new = (c_steps, c_sha, new_lineage, stage_id, cand_file)
                            out_rows.append(dict(
                                run_id="v17-r02", split=split, route=line, arm=arm, id=pid,
                                stratum=strata_all[pid], stage_order=step_order,
                                stage_id=stage_id, kind="optimizer",
                                input_refs=refs, seed=actual_seed,
                                before_steps=state[0], before_program_sha256=state[1],
                                candidate_steps=c_steps, candidate_program_sha256=c_sha,
                                after_steps=c_steps, program_sha256=c_sha,
                                net_saved=state[0] - c_steps, selected=1,
                                root=new_lineage[0][0], source=stage_id,
                                last=stage_id, lineage=fmt_lineage(new_lineage),
                                cpu_seconds="", status="selected",
                                reason=f"{stage_id} 严格缩短 {state[0] - c_steps} 步",
                            ))
                            state = new
                        else:
                            assert c_sha == state[1], (name, pid, "equal-length program changed")
                            out_rows.append(dict(
                                run_id="v17-r02", split=split, route=line, arm=arm, id=pid,
                                stratum=strata_all[pid], stage_order=step_order,
                                stage_id=stage_id, kind="optimizer",
                                input_refs=refs, seed=actual_seed,
                                before_steps=state[0], before_program_sha256=state[1],
                                candidate_steps="", candidate_program_sha256="",
                                after_steps=state[0], program_sha256=state[1],
                                net_saved=0, selected=0,
                                root=state[2][0][0], source=state[3],
                                last=state[2][-1][0], lineage=fmt_lineage(state[2]),
                                cpu_seconds="", status="unobservable",
                                reason="未严格缩短；run.py 只保留胜者，落选候选不可观察",
                            ))
                    states[split][line][arm][pid] = state
                    # sanity: last after equals arm output
                    assert state[0] == len(programs[passes[-1][1]][pid])
                    assert state[1] == digest(programs[passes[-1][1]][pid])

    # ---- summary statistics ----
    def arm_summary(split: str, line: str, arm: str) -> dict:
        ids = (COHORT_DIR / f"E2-{split}.ids").read_text().split()
        st = states[split][line][arm]
        base_steps = {"F": lambda k: int(base_rows[k]["fresh_steps"]),
                      "H": lambda k: int(base_rows[k]["best_steps"])}[line]
        total = sum(st[k][0] for k in ids)
        start_total = sum(base_steps(k) for k in ids)
        deltas = [base_steps(k) - st[k][0] for k in ids]
        groups = {}
        for g in ("independent", "bands", "compact"):
            ks = [k for k in ids if strata_all[k] == g]
            groups[g] = dict(n=len(ks), steps=sum(st[k][0] for k in ks),
                             net_saved=sum(base_steps(k) - st[k][0] for k in ks),
                             wins=sum(base_steps(k) > st[k][0] for k in ks))
        return dict(total_steps=total, net_saved=start_total - total,
                    wins=sum(d > 0 for d in deltas), ties=sum(d == 0 for d in deltas),
                    losses=sum(d < 0 for d in deltas), by_stratum=groups)

    def compare(split: str, line: str, arm: str) -> dict:
        ids = (COHORT_DIR / f"E2-{split}.ids").read_text().split()
        a = states[split][line]["A"]
        b = states[split][line][arm]
        base_steps = {"F": lambda k: int(base_rows[k]["fresh_steps"]),
                      "H": lambda k: int(base_rows[k]["best_steps"])}[line]
        a_minus_b = [a[k][0] - b[k][0] for k in ids]
        return dict(sum_a_minus_b=sum(a_minus_b),
                    b_strict_wins=sum(x > 0 for x in a_minus_b),
                    a_strict_wins=sum(x < 0 for x in a_minus_b),
                    ties=sum(x == 0 for x in a_minus_b),
                    b_unique_wins=sum(x > 0 and base_steps(k) == a[k][0]
                                      for x, k in zip(a_minus_b, ids)),
                    incremental_if_added_to_a=sum(
                        a[k][0] - min(a[k][0], b[k][0]) for k in ids),
                    meets_e2_threshold=(
                        sum(a_minus_b) >= 3 and sum(x > 0 for x in a_minus_b) >= 2),
                    b_win_ids=[k for x, k in zip(a_minus_b, ids) if x > 0])

    summary = {
        "round": "V17 R02 (E2)",
        "title": "同预算 reconnect：connect1 基线 A vs B1 双种子拆分 / B2 强形状（F/H，E2-dev 24 题；F 线 E2-check）",
        "configs": {
            "A": {"seed": 853227, "params": A["params"]},
            "B1": [{"seed": 853227, "params": B1[0]["params"]},
                   {"seed": 853228, "params": B1[1]["params"]}],
            "B2": {"seed": 604717, "params": B2["params"]},
        },
        "inputs": {
            "F": {"path": "submissions/joint-fresh-score-137137.csv", "sha256": start_sha["F"]},
            "H": {"path": "submissions/joint-hybrid-score-136460.csv", "sha256": start_sha["H"]},
        },
        "cohorts": {split: {
            "ids_sha256": __import__("hashlib").sha256(
                (COHORT_DIR / f"E2-{split}.ids").read_bytes()).hexdigest(),
            "n": 24,
        } for split in ("dev", "check")},
        "validation": validation,
        "timings": {
            "dev": json.loads((DEV / "timings.json").read_text()) if (DEV / "timings.json").exists() else {},
            "check": json.loads((CHECK / "timings.json").read_text()) if (CHECK / "timings.json").exists() else {},
        },
        "dev": {},
        "check": {},
        "ledger": {"rows": "docs/reports/v17-r02/rows.csv"},
        "conclusion": "",
    }
    for split, lines in RUNS.items():
        for line, arms in lines.items():
            summary[split].setdefault(line, {"arms": {}, "comparisons": {}})
            for arm in arms:
                summary[split][line]["arms"][arm] = arm_summary(split, line, arm)
            for arm in arms:
                if arm != "A":
                    summary[split][line]["comparisons"][arm] = compare(split, line, arm)
    summary["dev"]["gate"] = {
        line: {arm: summary["dev"][line]["comparisons"][arm]["meets_e2_threshold"]
               for arm in ("B1", "B2")}
        for line in ("F", "H")
    }
    if "F" in summary["check"]:
        summary["check"]["gate"] = {
            arm: summary["check"]["F"]["comparisons"][arm]["meets_e2_threshold"]
            for arm in ("B1",)
        }
        f_dev = summary["dev"]["F"]["comparisons"]["B1"]["meets_e2_threshold"]
        f_chk = summary["check"]["F"]["comparisons"]["B1"]["meets_e2_threshold"]
        summary["check"]["F"]["both_batches_pass_B1"] = bool(f_dev and f_chk)
    if "F" in summary["check"]:
        f_dev = summary["dev"]["F"]["comparisons"]["B1"]
        f_chk = summary["check"]["F"]["comparisons"]["B1"]
        both = bool(f_dev["meets_e2_threshold"] and f_chk["meets_e2_threshold"])
        summary["conclusion"] = (
            f"dev: F B1 达到 E2 门槛（Σ(A−B)=+{f_dev['sum_a_minus_b']}, "
            f"{f_dev['b_strict_wins']} 题严格胜），H B1 与 F/H B2 未达到；"
            f"check: F B1 {'通过' if f_chk['meets_e2_threshold'] else '未通过'} "
            f"（Σ(A−B)=+{f_chk['sum_a_minus_b']}, {f_chk['b_strict_wins']} 题严格胜）；"
            f"两批均通过={both}，F 线 B1 列为扩样候选（本轮未扩样），H 线停止。"
        )
    else:
        summary["conclusion"] = "dev 结果见 dev；check 尚未完成。"

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(out_rows)
    summary["ledger"]["rows_sha256"] = sha_file(OUT / "rows.csv")
    summary["ledger"]["rows_count"] = len(out_rows)
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({
        "dev": {line: summary["dev"][line]["comparisons"] for line in ("F", "H")},
        "check": {line: summary["check"][line]["comparisons"]
                  for line in ("F",) if line in summary["check"]},
        "gate": {"dev": summary["dev"]["gate"], "check": summary["check"].get("gate")},
        "rows": len(out_rows),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
