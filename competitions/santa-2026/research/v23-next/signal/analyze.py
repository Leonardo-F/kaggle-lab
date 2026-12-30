#!/usr/bin/env python3
"""Build the v23 signal per-puzzle ledger, summary and preregistered gate result.

Reads only the frozen cohort, the raw arm outputs in experiments/v23-next/signal
and the dual-replay receipts written by validate.py.  The gate thresholds and
definitions are the ones frozen in freeze.json; nothing is tuned here.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXP = ROOT / "experiments" / "v23-next" / "signal"
sys.path.insert(0, str(ROOT / "research" / "v22-roadmap"))
import cohorts as v22_cohorts  # noqa: E402

# ---- preregistered thresholds (also written into freeze.json) --------------
THRESH_SUM = 8
THRESH_WINS = 5
THRESH_SUM_EXCL = 4
CPU_NOMINAL = 300.0
CPU_LOW = 290.0
CPU_HIGH = 330.0
CPU_PER_PUZZLE_MAX = 6.0
CPU_REPORT_REL_TOL = 0.02
N = 100


def read_sub(path: Path):
    return {r["id"]: json.loads(r["program"])
            for r in csv.DictReader(open(path, newline=""))}


def parse_logs(arm: str):
    """Per-puzzle reported seconds and shard summary n's from v21.6 stdout logs."""
    per = {}
    summary_n = []
    log_files = sorted((EXP / f"work-{arm}").glob("log-*.txt"))
    for f in log_files:
        for line in f.read_text().splitlines():
            m = re.match(r"^\s+(scored_\d{4}):", line)
            if m:
                pid = m.group(1)
                t = re.search(r"/([0-9.]+)s\]\s*$", line)
                if t is None:
                    raise ValueError(f"cannot parse time: {line[-100:]}")
                if pid in per:
                    raise ValueError(f"duplicate log line for {pid} in {f.name}")
                per[pid] = float(t.group(1))
            if "[V21_TRIWALK_PRO SUMMARY]" in line:
                m2 = re.search(r"\bn=(\d+)\b", line)
                if m2:
                    summary_n.append(int(m2.group(1)))
    return per, summary_n, len(log_files)


def main():
    cohort = json.loads((HERE / "cohort.json").read_text())
    ids = cohort["ids"]
    assert len(ids) == N and len(set(ids)) == N
    rows = {r["id"]: r for r in csv.DictReader(open(HERE / "subset_puzzles.csv", newline=""))}
    strata = {i: v22_cohorts.stratum(rows[i]) for i in ids}

    v19 = read_sub(ROOT / "experiments" / "v19-full" / "v19.csv")
    bzero_csv = read_sub(EXP / "B-zero.csv")
    bzero_json = json.loads((EXP / "B-zero.json").read_text())
    a_after = read_sub(EXP / "after-A.csv")
    b_after = read_sub(EXP / "after-B.csv")
    inp_a = read_sub(EXP / "input-A.csv")
    inp_b = read_sub(EXP / "input-B.csv")
    run = json.loads((EXP / "after_run.json").read_text())
    validation = json.loads((HERE / "validation.json").read_text())

    assert set(ids) <= set(v19), "v19.csv missing cohort ids"
    assert set(bzero_csv) == set(ids) == set(a_after) == set(b_after) == set(inp_a) == set(inp_b)
    # input integrity
    assert all(inp_a[i] == v19[i] for i in ids), "input-A is not the v19 subset"
    assert all(inp_b[i] == bzero_csv[i] for i in ids), "input-B is not B-zero"
    assert all(bzero_json["result"][i]["steps"] == len(bzero_csv[i]) for i in ids)
    assert all(bzero_json["result"][i].get("error") is None for i in ids)
    # optimizer only accepts strictly shorter programs
    assert all(len(a_after[i]) <= len(v19[i]) for i in ids)
    assert all(len(b_after[i]) <= len(bzero_csv[i]) for i in ids)

    cpu_a, sum_n_a, nlog_a = parse_logs("A")
    cpu_b, sum_n_b, nlog_b = parse_logs("B")
    assert set(cpu_a) == set(ids) == set(cpu_b), "v21 log ids do not match cohort"

    per = []
    for pid in ids:
        az, bz = len(v19[pid]), len(bzero_csv[pid])
        aa, ba = len(a_after[pid]), len(b_after[pid])
        d0, d1 = az - bz, aa - ba
        per.append(dict(
            id=pid, stratum=strata[pid],
            A_zero=az, B_zero=bz, A_minus_B_zero=d0,
            A_after=aa, B_after=ba, A_minus_B_after=d1,
            A_saved=az - aa, B_saved=bz - ba,
            bare_winner=("B" if d0 > 0 else "A" if d0 < 0 else "tie"),
            after_winner=("B" if d1 > 0 else "A" if d1 < 0 else "tie"),
            A_cpu_reported=cpu_a[pid], B_cpu_reported=cpu_b[pid],
            source_A="experiments/v19-full/v19.csv",
            source_B="research/v22-roadmap/fromzero/chain.py::search_v19_compilechoice",
            source_after="v21.6 (--cpu --multi-temp --threads 1 --time 3 --seed 20261232)",
        ))

    def agg(sub):
        d0 = [r["A_minus_B_zero"] for r in sub]
        d1 = [r["A_minus_B_after"] for r in sub]
        return dict(
            n=len(sub),
            A_zero=sum(r["A_zero"] for r in sub), B_zero=sum(r["B_zero"] for r in sub),
            A_after=sum(r["A_after"] for r in sub), B_after=sum(r["B_after"] for r in sub),
            sum_A_minus_B_zero=sum(d0), sum_A_minus_B_after=sum(d1),
            bare_wins_B=sum(x > 0 for x in d0), bare_losses_B=sum(x < 0 for x in d0),
            bare_ties=sum(x == 0 for x in d0),
            after_wins_B=sum(x > 0 for x in d1), after_losses_B=sum(x < 0 for x in d1),
            after_ties=sum(x == 0 for x in d1),
            A_saved=sum(r["A_saved"] for r in sub), B_saved=sum(r["B_saved"] for r in sub),
        )

    overall = agg(per)
    by_stratum = {s: agg([r for r in per if r["stratum"] == s])
                  for s in ("independent", "bands", "compact")}

    d_after = overall["sum_A_minus_B_after"]
    wins_after = overall["after_wins_B"]
    positive = [r for r in per if r["A_minus_B_after"] > 0]
    if positive:
        largest = max(r["A_minus_B_after"] for r in positive)
        excluded = sorted(r["id"] for r in positive
                          if r["A_minus_B_after"] == largest)[0]
        sum_excl = d_after - largest
    else:
        largest, excluded, sum_excl = 0, None, d_after

    # ---- validity: dual replay receipts -----------------------------------
    val_by_name = {r["name"]: r for r in validation["results"]}
    expected_scores = {
        "A-zero": overall["A_zero"], "B-zero": overall["B_zero"],
        "A-after": overall["A_after"], "B-after": overall["B_after"],
    }
    replay_ok = validation.get("all_ok") is True and all(
        val_by_name[name]["ok"] and
        val_by_name[name]["python"].get("puzzles") == N and
        val_by_name[name]["python"].get("validated") == N and
        val_by_name[name]["bigint"].get("puzzles") == N and
        val_by_name[name]["bigint"].get("validated") == N and
        val_by_name[name]["python"].get("score") == expected_scores[name] and
        val_by_name[name]["bigint"].get("score") == expected_scores[name]
        for name in expected_scores
    )

    # ---- validity: CPU budget ---------------------------------------------
    cpu_checks = {}
    for arm, reported, sum_n, nlog in (
            ("A", cpu_a, sum_n_a, nlog_a), ("B", cpu_b, sum_n_b, nlog_b)):
        r = run["runs"][arm]
        measured = float(r["cpu_seconds"])
        rep_sum = round(sum(reported.values()), 3)
        rel = abs(rep_sum - measured) / measured
        checks = dict(
            measured_cpu_seconds=measured,
            reported_cpu_sum=rep_sum,
            reported_cpu_max=max(reported.values()),
            reported_cpu_min=min(reported.values()),
            reported_vs_measured_rel_diff=round(rel, 5),
            puzzle_log_lines=len(reported),
            shard_logs=nlog,
            shard_summary_count=len(sum_n),
            shard_summary_n_sum=sum(sum_n),
            shard_seen=r.get("seen"),
            manifest_seed=run.get("seed"), manifest_budget=run.get("budget_cpu_seconds"),
            manifest_jobs=run.get("jobs"), flags=run.get("flags"),
            input_sha256=r.get("input_sha256"),
            output_sha256=r.get("output_sha256"),
        )
        checks["passed"] = bool(
            run.get("seed") == 20261232 and
            float(run.get("budget_cpu_seconds", 0)) == 3.0 and
            run.get("jobs") == 8 and
            run.get("flags") == ["--cpu", "--multi-temp", "--threads", "1", "--time",
                                 "3.0", "--seed", "20261232"] and
            len(reported) == N and set(reported) == set(ids) and
            nlog == 8 and len(sum_n) == 8 and sum(sum_n) == N and
            r.get("seen") == N and
            CPU_LOW <= measured <= CPU_HIGH and
            max(reported.values()) <= CPU_PER_PUZZLE_MAX and
            rel <= CPU_REPORT_REL_TOL and
            all(len(a_after[i]) <= len(v19[i]) for i in ids) and
            all(len(b_after[i]) <= len(bzero_csv[i]) for i in ids)
        )
        cpu_checks[arm] = checks
    cpu_ok = cpu_checks["A"]["passed"] and cpu_checks["B"]["passed"]

    conditions = [
        dict(id="G1_sum_A_minus_B_after", description="sum_i (A_after_i - B_after_i) >= 8",
             observed=d_after, threshold=THRESH_SUM, passed=bool(d_after >= THRESH_SUM)),
        dict(id="G2_B_strict_wins", description="count(B_after_i < A_after_i) >= 5",
             observed=wins_after, threshold=THRESH_WINS, passed=bool(wins_after >= THRESH_WINS)),
        dict(id="G3_sum_excl_largest_win",
             description=("sum_i d_i minus the single largest positive d_i (d_i=A_after-B_after; "
                          "tie-break smallest id) >= 4"),
             observed=sum_excl, threshold=THRESH_SUM_EXCL,
             largest_win=largest, largest_win_id=excluded,
             passed=bool(sum_excl >= THRESH_SUM_EXCL)),
        dict(id="G4_dual_replay", description=("A-zero, B-zero, A-after, B-after each 100/100 "
                                               "under src/verify.py and replay.cjs; shared fields "
                                               "equal; score equals CSV length sum"),
             observed=validation.get("all_ok"), threshold=True, passed=bool(replay_ok)),
        dict(id="G5_cpu_budget",
             description=("both after arms: seed 20261232, budget 3.0 CPU s, 8 shards, "
                          "100 puzzle log lines, no shard/summary accounting gap, measured "
                          "child CPU in [290,330] s, per-puzzle log <= 6.0 s, reported sum "
                          "within 2% of measured, optimizer never longer than input"),
             observed=dict(A=cpu_checks["A"]["measured_cpu_seconds"],
                           B=cpu_checks["B"]["measured_cpu_seconds"]),
             threshold=dict(low=CPU_LOW, high=CPU_HIGH,
                            per_puzzle_max=CPU_PER_PUZZLE_MAX,
                            report_rel_tol=CPU_REPORT_REL_TOL),
             passed=bool(cpu_ok)),
    ]
    all_passed = all(c["passed"] for c in conditions)

    # ---- write ledger.csv --------------------------------------------------
    ledger_fields = ["id", "stratum", "A_zero", "B_zero", "A_minus_B_zero",
                     "A_after", "B_after", "A_minus_B_after", "A_saved", "B_saved",
                     "bare_winner", "after_winner", "A_cpu_reported", "B_cpu_reported",
                     "source_A", "source_B", "source_after"]
    with open(HERE / "ledger.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ledger_fields)
        w.writeheader()
        w.writerows(per)

    v22_reference = {
        "dev": dict(n=24, A_zero=3487, B_zero=3496, A_after=3462, B_after=3447,
                    A_minus_B_zero=-9, A_minus_B_after=15, wins=12, losses=6, ties=6),
        "holdout": dict(n=100, A_zero=12475, B_zero=12485, A_after=12333, B_after=12326,
                        A_minus_B_zero=-10, A_minus_B_after=7, wins=29, losses=22, ties=49),
        "total": dict(n=124, A_zero=15962, B_zero=15981, A_after=15795, B_after=15773,
                      A_minus_B_zero=-19, A_minus_B_after=22),
        "source": "docs/reports/v22-fromzero/report.md sections 3-5",
    }

    summary = dict(
        schema=1,
        generated_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        cohort=dict(ids_sha256=cohort["ids_sha256"],
                    subset_puzzles_sha256=cohort["subset_puzzles_sha256"],
                    selected_by_stratum=cohort["selected_by_stratum"]),
        overall=overall,
        by_stratum=by_stratum,
        largest_B_win_after=dict(value=largest, id=excluded),
        sum_excluding_largest_B_win_after=sum_excl,
        zero_summary=dict(
            A_zero=overall["A_zero"], B_zero=overall["B_zero"],
            sum_A_minus_B=overall["sum_A_minus_B_zero"],
            wins_B=overall["bare_wins_B"], losses_B=overall["bare_losses_B"],
            ties=overall["bare_ties"]),
        after_summary=dict(
            A_after=overall["A_after"], B_after=overall["B_after"],
            sum_A_minus_B=overall["sum_A_minus_B_after"],
            wins_B=overall["after_wins_B"], losses_B=overall["after_losses_B"],
            ties=overall["after_ties"]),
        cpu=cpu_checks,
        after_run=dict(seed=run["seed"], budget=run["budget_cpu_seconds"],
                       jobs=run["jobs"], flags=run["flags"],
                       binary=run["binary"], binary_sha256=run["binary_sha256"],
                       run_utc=run["run_utc"]),
        validation=dict(all_ok=bool(replay_ok), summary_file="validation.json"),
        gate=dict(conditions=conditions, decision="PASS" if all_passed else "NOT CONFIRMED",
                  all_passed=bool(all_passed)),
        reference_v22=v22_reference,
        notes=[
            "single pre-registered seed 20261232; no seed scan and no rerun",
            "primary gate is on after-optimizer sums; bare delta is secondary only",
        ],
    )
    (HERE / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    gate = dict(decision=summary["gate"]["decision"], all_passed=bool(all_passed),
                evaluated_utc=summary["generated_utc"],
                thresholds=dict(sum_A_minus_B_after=THRESH_SUM, B_strict_wins=THRESH_WINS,
                                sum_excluding_largest_win=THRESH_SUM_EXCL,
                                cpu_low=CPU_LOW, cpu_high=CPU_HIGH),
                conditions=conditions)
    (HERE / "gate.json").write_text(json.dumps(gate, indent=2) + "\n")

    print(json.dumps(dict(overall=overall, by_stratum=by_stratum,
                          largest_B_win_after=dict(value=largest, id=excluded),
                          sum_excluding_largest_B_win_after=sum_excl,
                          gate={c["id"]: c["passed"] for c in conditions},
                          decision=summary["gate"]["decision"]), indent=2))
    print(json.dumps(cpu_checks, indent=2))


if __name__ == "__main__":
    main()
