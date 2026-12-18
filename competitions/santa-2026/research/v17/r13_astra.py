#!/usr/bin/env python3
"""V17 R13: V16 Astra exchange/residue strategy screen on v2-dev (F5 base).

Reads experiments/v17-r12-astra/dev-*.csv + replay JSON + timings and writes
docs/reports/v17-r13/{rows.csv,summary.json}. All strategies are tested on the
same 24 tasks; none reaches the 3-step/2-task gate, so no check/full follows.
Run from competitions/santa-2026: python research/v17/r13_astra.py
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

RUN = ROOT / "experiments/v17-r12-astra"
OUT = ROOT / "docs/reports/v17-r13"
COHORT = ROOT / "experiments/roadmap-cohorts-v2/v2-dev.ids"
BASE_CSV = ROOT / "submissions/joint-fresh-score-134336.csv"
R09_ROWS = ROOT / "docs/reports/v17-r09/rows.csv"
ALIAS = "F5@submissions/joint-fresh-score-134336.csv"

ARMS = [
    ("exchange-beam", "exchange-beam", 108, 1550, 573011),
    ("exchange-wide", "exchange-wide", 64, 1300, 20261210),
    ("exchange-weave", "exchange-weave", 109, 1300, 7717),
    ("exchange", "exchange", 140, 1300, 111),
    ("exchange-deep", "exchange-beam", 230, 1400, 77131),
    ("exchange-pair", "exchange-pair", 108, 1250, 67111),
    ("residue", "residue", 27, 14, 20261210),
    ("residue-window", "residue-window", 55, 30, 20261210),
    ("residue-weave", "residue-weave", 45, 24, 20261210),
]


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


def read_time(path: Path) -> dict:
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
    ids = COHORT.read_text().split()
    assert len(ids) == len(set(ids)) == 24
    base_prog = read_programs(BASE_CSV)
    base_prog = {k: base_prog[k] for k in ids}
    base_state = {r["id"]: r for r in read_rows(R09_ROWS)
                  if r["route"] == "F" and r["stage_order"] == "2"}
    assert set(base_prog) <= set(base_state)
    for pid in ids:
        assert int(base_state[pid]["after_steps"]) == len(base_prog[pid])
        assert base_state[pid]["program_sha256"] == digest(base_prog[pid])

    rows = []
    arms_summary = {}
    validation = {}
    for arm, strategy, trials, budget, seed in ARMS:
        path = RUN / f"dev-{arm}.csv"
        prog = read_programs(path)
        assert set(prog) == set(base_prog)
        py = json.loads((RUN / f"dev-{arm}.python.json").read_text())
        bi = json.loads((RUN / f"dev-{arm}.bigint.json").read_text())
        assert py["validated"] == 24 and all(bi[k] == v for k, v in py.items())
        assert py["submission_sha256"] == sha(path)
        validation[arm] = {"score": py["score"], "max_steps": py["max_steps"],
                           "csv_sha256": py["submission_sha256"]}
        saved = wins = ties = losses = 0
        bs = Counter()
        bw = Counter()
        total = 0
        for pid in ids:
            before = base_prog[pid]
            after = prog[pid]
            assert len(after) <= len(before)
            d = len(before) - len(after)
            total += len(after)
            saved += d
            b = base_state[pid]
            bsteps = int(b["after_steps"])
            bsha = b["program_sha256"]
            blineage = parse_lineage(b["lineage"])
            improved = d > 0
            if improved:
                wins += 1
                nl = blineage + [(arm, len(after))]
                status, reason = "selected", f"{arm} 严格缩短 {d} 步"
                csteps, csha = len(after), digest(after)
                bs[strata[pid]] += d
                bw[strata[pid]] += 1
            elif d == 0:
                ties += 1
                nl = blineage
                status = "unobservable"
                reason = "未严格缩短；输出保留 baseline，候选不可观察"
                csteps, csha = "", ""
            else:
                losses += 1
                raise AssertionError((arm, pid))
            rows.append(dict(
                run_id="v17-r13", split="v2-dev", route="F", arm=arm, id=pid,
                stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                input_refs=f"{ALIAS}:{bsha}", seed="",
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps="", candidate_program_sha256="",
                after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                lineage=fmt(blineage), cpu_seconds="", status="base",
                reason="本轮起点（F5）",
            ))
            rows.append(dict(
                run_id="v17-r13", split="v2-dev", route="F", arm=arm, id=pid,
                stratum=strata[pid], stage_order=2, stage_id=arm, kind="optimizer",
                input_refs=(f"{ALIAS}:{bsha}|{arm}@experiments/v17-r12-astra/"
                            f"dev-{arm}.csv:{csha if improved else 'unobservable'}"),
                seed=seed,
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps=csteps, candidate_program_sha256=csha,
                after_steps=len(after), program_sha256=digest(after),
                net_saved=d, selected=int(improved),
                root=nl[0][0], source=(arm if improved else b["source"]),
                last=nl[-1][0], lineage=fmt(nl), cpu_seconds="",
                status=status, reason=reason,
            ))
        arms_summary[arm] = dict(
            strategy=strategy, trials=trials, pair_budget=budget, seed=seed,
            saved=saved, wins=wins, ties=ties, losses=losses, total_steps=total,
            by_stratum_saved={g: bs[g] for g in ("independent", "bands", "compact")},
            by_stratum_wins={g: bw[g] for g in ("independent", "bands", "compact")},
            time=read_time(RUN / f"dev-{arm}.time"),
            csv_sha256=sha(path),
        )

    # ledger invariants
    by_key = {}
    for r in rows:
        by_key.setdefault((r["arm"], r["id"]), []).append(r)
    for (arm, pid), rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == [1, 2]
        assert int(rs[0]["after_steps"]) == int(rs[1]["before_steps"])
        assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
        assert int(rs[1]["net_saved"]) == int(rs[1]["before_steps"]) - int(rs[1]["after_steps"])
        assert int(rs[1]["selected"]) == int(int(rs[1]["net_saved"]) > 0)
    for arm, st in arms_summary.items():
        assert sum(int(r["net_saved"]) for r in rows if r["arm"] == arm) == st["saved"]

    best = max(arms_summary, key=lambda a: (arms_summary[a]["saved"], arms_summary[a]["wins"]))
    gate = {"required_saved": 3, "required_wins": 2,
            "best_arm": best, "best_saved": arms_summary[best]["saved"],
            "best_wins": arms_summary[best]["wins"],
            "passed": arms_summary[best]["saved"] >= 3 and arms_summary[best]["wins"] >= 2}
    assert not gate["passed"]

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    summary = {
        "round": "V17 R13",
        "title": "V16 Astra exchange/residue 方案在 v2-dev（F5=134,336）上的小批筛选：全部 0–1 步，停止",
        "context": {
            "base": {"path": "submissions/joint-fresh-score-134336.csv",
                     "sha256": sha(BASE_CSV), "score": 134336},
            "cohort": {"file": "experiments/roadmap-cohorts-v2/v2-dev.ids",
                       "sha256": sha(COHORT), "n": 24},
            "reference": "V16 Astra 文档（origin/research/santa-v16-astra:competitions/santa-2026/docs/v16-astra.md）"
                         "的 exchange / residue / 交错调度优化器；代码在当前分支 src/algorithms/exchange.py 与"
                         " graph_solver.py --mode optimize --strategy ...。",
        },
        "arms": arms_summary,
        "gate": gate,
        "validation": validation,
        "decision": "stop: no arm reaches saved>=3 & wins>=2; no check/full run",
        "ledger": {"rows": "docs/reports/v17-r13/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows)},
        "conclusion": "9 个 Astra 配置在 v2-dev 24 题上最多只省 1 步（exchange、exchange-deep 各 1/1；v2-dev 与 E1–E3 有 4 题重叠，见 R11 审计注记），"
                      "其余 7 个为 0；远低于 3 步 / 2 题门槛。判定 Astra 局部改写对当前 134k 级 F5 无明确增益，"
                      "不扩到 check/千题；记录为负结果。",
        "next": "回到 reconnect 配置族（新 seed / 参数）；R11 之后 F6=134,032，R12 已把 H 融合到 133,792。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"gate": gate,
                      "arms": {k: (v["saved"], v["wins"]) for k, v in arms_summary.items()},
                      "rows": len(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
