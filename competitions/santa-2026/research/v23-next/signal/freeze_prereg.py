#!/usr/bin/env python3
"""Write the pre-registered design / gate for the v23 signal replication.

Run once, BEFORE any arm of this study has been evaluated.  The resulting
``freeze.json`` is the authoritative preregistration; its SHA-256 is recorded in
``freeze.sha256`` together with the cohort files.  Do not edit either after the
runs start.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def main():
    cohort = json.loads((HERE / "cohort.json").read_text())
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    tracked_artifacts = [
        "data/puzzles.csv",
        "experiments/v19-full/v19.csv",
        "research/v22-roadmap/cohorts.json",
        "research/v22-roadmap/cohorts.py",
        "research/v22-roadmap/fromzero/chain.py",
        "research/v22-roadmap/window_ab.py",
        "experiments/v22-roadmap/fromzero/compilebuild/bands",
        "experiments/v22-roadmap/fromzero/compilebuild/cold",
        "experiments/v22-roadmap/fromzero/compilebuild/ladder",
        "experiments/v22-roadmap/fromzero/compilebuild/latent",
        "experiments/v22-roadmap/fromzero/compilebuild/refine",
        "experiments/native-current/walk",
        "experiments/native-current/split",
        "experiments/native-current/cascade",
        "experiments/native-current/manifest.json",
        "experiments/v21-tools/v21_triwalk_pro",
        "experiments/v21-tools/libreg_compiler.so",
        "src/verify.py",
        "src/algorithms/staged_v19.py",
        "src/algorithms/raw_v18.py",
        "src/algorithms/cone_graph.py",
        "src/algorithms/common.py",
        "src/algorithms/construct.py",
        "research/joint-search/replay.cjs",
        "docs/reports/v22-fromzero/report.md",
    ]
    artifact_hashes = {p: sha(ROOT / p) for p in tracked_artifacts}

    scripts = [
        "research/v23-next/signal/build_cohort.py",
        "research/v23-next/signal/run_b.py",
        "research/v23-next/signal/run_after.py",
        "research/v23-next/signal/validate.py",
        "research/v23-next/signal/analyze.py",
    ]
    code_hashes = {p: sha(ROOT / p) for p in scripts}
    cohort_hashes = {
        "research/v23-next/signal/cohort.json": sha(HERE / "cohort.json"),
        "research/v23-next/signal/subset_puzzles.csv": sha(HERE / "subset_puzzles.csv"),
        "research/v23-next/signal/subset_ids.txt": sha(HERE / "subset_ids.txt"),
    }
    code_hashes.update(cohort_hashes)

    head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    branch = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--abbrev-ref", "HEAD"],
                                     text=True).strip()
    status = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"], text=True)
    diffstat = subprocess.check_output(["git", "-C", str(ROOT), "diff", "--stat"], text=True)

    freeze = {
        "schema": 1,
        "study": ("v23 signal replication: compile-length from-zero constructor choice (B) vs "
                  "V19 (A), bare and after the same v21.6 3 CPU s optimizer on a fresh "
                  "100-puzzle cohort"),
        "preregistered_utc": now,
        "status": "PREREGISTERED BEFORE ANY v23 ARM WAS EVALUATED; not to be edited after runs",
        "background": (
            "v22 dev 24 and holdout 100 showed bare A=V19 better than B=compile-length choice "
            "(A-B = -9 and -10), but after the same v21.6 3 CPU s optimizer A-B = +15 and +7 "
            "(+22 over 124).  That after-optimizer sign was not a preregistered v22 gate "
            "conclusion.  This study is a one-shot replication on 100 puzzles that v22 did not "
            "use, with the gate fixed before any v23 arm result is observed."
        ),
        "cohort": {
            "file": "research/v23-next/signal/cohort.json",
            "sha256": cohort_hashes["research/v23-next/signal/cohort.json"],
            "subset_puzzles": "research/v23-next/signal/subset_puzzles.csv",
            "subset_puzzles_sha256": cohort["subset_puzzles_sha256"],
            "ids_sha256": cohort["ids_sha256"],
            "n": cohort["selected_n"],
            "by_stratum": cohort["selected_by_stratum"],
            "pool": cohort["pool"],
            "selection_rule": cohort["selection_rule"],
            "prefix": cohort["prefix"],
            "exclusions": (
                "all 1000 official puzzles minus v22 dev+holdout (124) minus the v22 exclusion "
                "set (345 reported ids; 315 are actual puzzle ids, 30 are quoted 4-digit ids that "
                "do not exist in puzzles.csv). Remaining pool = 561: independent 96, bands 70, "
                "compact 395. Quotas 24/21/55 all fit (shortfall 0)."
            ),
        },
        "arms": {
            "A_zero": {
                "definition": "V19 program for each cohort id, read verbatim from experiments/v19-full/v19.csv",
                "source": "experiments/v19-full/v19.csv",
                "source_sha256": artifact_hashes["experiments/v19-full/v19.csv"],
                "n": 100,
            },
            "B_zero": {
                "definition": ("from-zero compile-length two-stage constructor choice: "
                               "research/v22-roadmap/fromzero/chain.py::search_v19_compilechoice(row) "
                               "with the same compilebuild constructors and native optimizers as v22, "
                               "run unchanged via research/v23-next/signal/run_b.py (8 processes)"),
                "chain_sha256": artifact_hashes["research/v22-roadmap/fromzero/chain.py"],
                "drivers": {
                    "run_b.py": code_hashes["research/v23-next/signal/run_b.py"],
                },
                "n": 100,
            },
            "A_after": {
                "definition": ("run_v21_arm(A_zero, subset_puzzles, budget=3.0 CPU s, seed=20261232, "
                               "jobs=8) using the v21.6 binary with --cpu --multi-temp --threads 1"),
                "helper": "research/v22-roadmap/window_ab.py::run_v21_arm (unchanged, seed passed explicitly)",
                "helper_sha256": artifact_hashes["research/v22-roadmap/window_ab.py"],
                "binary_sha256": artifact_hashes["experiments/v21-tools/v21_triwalk_pro"],
            },
            "B_after": {
                "definition": ("run_v21_arm(B_zero, subset_puzzles, budget=3.0 CPU s, seed=20261232, "
                               "jobs=8) using the same v21.6 binary and flags as A_after"),
                "helper": "research/v22-roadmap/window_ab.py::run_v21_arm (unchanged, seed passed explicitly)",
                "helper_sha256": artifact_hashes["research/v22-roadmap/window_ab.py"],
                "binary_sha256": artifact_hashes["experiments/v21-tools/v21_triwalk_pro"],
            },
        },
        "after_optimizer": {
            "binary": "experiments/v21-tools/v21_triwalk_pro",
            "binary_sha256": artifact_hashes["experiments/v21-tools/v21_triwalk_pro"],
            "seed": 20261232,
            "seed_note": "NEW fixed seed, distinct from v22's 20261228; no seed scan",
            "budget_cpu_seconds": 3.0,
            "jobs": 8,
            "flags": ["--cpu", "--multi-temp", "--threads", "1", "--time", "3.0", "--seed", "20261232"],
            "driver": "research/v23-next/signal/run_after.py",
            "driver_sha256": code_hashes["research/v23-next/signal/run_after.py"],
        },
        "gate": {
            "primary": [
                {
                    "id": "G1_sum_A_minus_B_after",
                    "statement": "sum over 100 ids of (A_after - B_after) >= 8",
                    "threshold": 8,
                },
                {
                    "id": "G2_B_strict_wins",
                    "statement": "count of ids with B_after < A_after (strict B wins) >= 5",
                    "threshold": 5,
                },
                {
                    "id": "G3_sum_excluding_largest_win",
                    "statement": ("let d_i = A_after_i - B_after_i. Remove one puzzle attaining "
                                  "max_i d_i if max_i d_i > 0 (tie-break: lexicographically smallest "
                                  "id); the remaining sum must be >= 4. If max_i d_i <= 0, no win "
                                  "is removed and the sum is unchanged."),
                    "threshold": 4,
                },
            ],
            "validity": [
                {
                    "id": "G4_dual_replay",
                    "statement": ("A-zero, B-zero, A-after and B-after CSVs each pass "
                                  "python3 src/verify.py and node research/joint-search/replay.cjs "
                                  "on subset_puzzles.csv with 100/100 validated; both receipts agree "
                                  "on every shared field; Python score equals the CSV program-length sum."),
                },
                {
                    "id": "G5_cpu_budget",
                    "statement": ("both after arms ran with seed 20261232 / budget 3.0 CPU s / "
                                  "8 shards / the exact flags above; 100 unique puzzle log lines; "
                                  "8 shard summaries whose n sums to 100; after_run seen == 100; "
                                  "measured child CPU per arm in [290, 330] s; every logged "
                                  "per-puzzle CPU <= 6.0 s; logged sum within 2% of measured "
                                  "child CPU; optimizer output never longer than its input."),
                    "cpu_low": 290.0,
                    "cpu_high": 330.0,
                    "per_puzzle_max": 6.0,
                    "report_rel_tol": 0.02,
                },
            ],
            "decision_rule": (
                "PASS iff G1, G2, G3, G4 and G5 are ALL true. Otherwise the preregistered "
                "replication is NOT CONFIRMED. No post-hoc threshold change, no extra seeds, "
                "no rerun of the same cohort."
            ),
            "secondary": (
                "Bare (zero-optimizer) sum(A_zero - B_zero), bare wins/losses/ties, per-stratum "
                "breakdowns and largest-win details are reported descriptively only.  v22's bare "
                "difference was negative (-9 dev, -10 holdout), so a negative bare delta is the "
                "expected direction and does not by itself fail the gate."
            ),
        },
        "reference_v22": {
            "source": "docs/reports/v22-fromzero/report.md sections 3-5",
            "dev_24": {"A_zero": 3487, "B_zero": 3496, "A_minus_B_zero": -9,
                       "A_after": 3462, "B_after": 3447, "A_minus_B_after": 15,
                       "wins": 12, "losses": 6, "ties": 6},
            "holdout_100": {"A_zero": 12475, "B_zero": 12485, "A_minus_B_zero": -10,
                            "A_after": 12333, "B_after": 12326, "A_minus_B_after": 7,
                            "wins": 29, "losses": 22, "ties": 49},
            "total_124": {"A_zero": 15962, "B_zero": 15981, "A_minus_B_zero": -19,
                          "A_after": 15795, "B_after": 15773, "A_minus_B_after": 22},
        },
        "artifact_hashes": artifact_hashes,
        "code_hashes": code_hashes,
        "repository": {
            "worktree": str(ROOT.parents[1]),
            "branch": branch,
            "head": head,
            "git_status_porcelain_at_freeze": status,
            "git_diff_stat_at_freeze": diffstat,
            "note": "no commit, no push; this study writes only research/v23-next/signal/, experiments/v23-next/signal/ and docs/reports/v23-next/signal.md",
        },
    }

    (HERE / "freeze.json").write_text(json.dumps(freeze, indent=2) + "\n")
    freeze_sha = sha(HERE / "freeze.json")
    lines = [
        f"{freeze_sha}  research/v23-next/signal/freeze.json",
        f"{cohort_hashes['research/v23-next/signal/cohort.json']}  research/v23-next/signal/cohort.json",
        f"{cohort_hashes['research/v23-next/signal/subset_puzzles.csv']}  research/v23-next/signal/subset_puzzles.csv",
        f"{cohort_hashes['research/v23-next/signal/subset_ids.txt']}  research/v23-next/signal/subset_ids.txt",
    ]
    (HERE / "freeze.sha256").write_text("\n".join(lines) + "\n")
    print("freeze.json sha256:", freeze_sha)
    print("\n".join(lines))
    print("preregistered_utc:", now)


if __name__ == "__main__":
    main()
