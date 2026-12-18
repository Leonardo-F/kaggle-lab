#!/usr/bin/env python3
"""V17 R29: v4-dev screen of forced single-root and forced pivot reconnect variants."""
from __future__ import annotations
import csv, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest  # noqa: E402
from inputs import starts, has_band  # noqa: E402

RUN = ROOT / "experiments/v17-r29-screen"
OUT = ROOT / "docs/reports/v17-r29"
COHORT = ROOT / "experiments/roadmap-cohorts-v4"
F13 = ROOT / "submissions/joint-fresh-score-133345.csv"
ALIAS = "F13@submissions/joint-fresh-score-133345.csv"
SEED = 604728
ARMS = [
    ("long", "reconnect", [2600, 17, 7, 5, 2, 9, 520]),
    ("multibias", "reconnect_multi", [2600, 17, 15, 5, 2, 9, 520]),
    ("single", "reconnect_single", [2600, 17, 15, 5, 2, 9, 520]),
    ("pivot", "reconnect_pivot", [2600, 17, 15, 5, 2, 9, 520]),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rows(p: Path) -> list[dict]:
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def programs(p: Path) -> dict[str, list]:
    with p.open(newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def lineage(s: str) -> list[tuple[str, int]]:
    return [(t.rsplit("=", 1)[0], int(t.rsplit("=", 1)[1])) for t in s.split(">")]


def fmt(lin: list[tuple[str, int]]) -> str:
    return ">".join(f"{a}={b}" for a, b in lin)


def timing(p: Path) -> dict:
    out = {}
    for line in p.read_text().splitlines():
        b = line.split()
        if len(b) == 2 and b[0] in ("real", "user", "sys"):
            out[b[0]] = float(b[1])
    return out


def main() -> None:
    official = {r["id"]: r for r in rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = (COHORT / "v4-dev.ids").read_text().split()
    assert len(ids) == len(set(ids)) == 24
    # disjointness from every earlier cohort
    old = set()
    for p in (ROOT / "experiments/roadmap-cohorts-v1").glob("*.ids"):
        old |= set(p.read_text().split())
    for v in ("v2", "v3"):
        for sp in ("dev", "check"):
            old |= set((ROOT / f"experiments/roadmap-cohorts-{v}/{v}-{sp}.ids").read_text().split())
    assert not (set(ids) & old)
    base = programs(F13)
    state = {}
    for r in rows(ROOT / "docs/reports/v17-r27/rows.csv"):
        if r["split"] != "full1000" or r["route"] != "F":
            continue
        state[r["id"]] = r  # r27 rows have base then optimizer; last wins
    for pid in ids:
        assert int(state[pid]["after_steps"]) == len(base[pid])
        assert state[pid]["program_sha256"] == digest(base[pid])

    out_rows = []
    arms = {}
    validation = {}
    for arm, exe, params in ARMS:
        path = RUN / f"{arm}.csv"
        prog = programs(path)
        assert set(prog) == set(base)
        py = json.loads((RUN / f"{arm}.python.json").read_text())
        bi = json.loads((RUN / f"{arm}.bigint.json").read_text())
        assert py["validated"] == 1000 and all(bi[k] == v for k, v in py.items())
        assert py["submission_sha256"] == sha(path)
        validation[arm] = {"score": py["score"], "max_steps": py["max_steps"],
                           "csv_sha256": py["submission_sha256"]}
        saved = wins = ties = 0
        bs = Counter(); bw = Counter()
        for pid in ids:
            b = state[pid]; bsteps = int(b["after_steps"]); bsha = b["program_sha256"]
            bl = lineage(b["lineage"]); asteps = len(prog[pid]); asha = digest(prog[pid])
            assert asteps <= bsteps
            d = bsteps - asteps; saved += d; ties += int(d == 0)
            if d > 0:
                wins += 1; nl = bl + [(arm, asteps)]; bs[strata[pid]] += d; bw[strata[pid]] += 1
                status = "selected"; reason = f"{arm} 严格缩短 {d} 步"
                csteps, csha = asteps, asha
            else:
                nl = bl; status = "unobservable"; csteps = csha = ""
                reason = "未严格缩短；run.py 只保留胜者，落选候选不可观察"
            out_rows.append(dict(run_id="v17-r29", split="v4-dev", route="F", arm=arm, id=pid,
                                 stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                                 input_refs=f"{ALIAS}:{bsha}", seed="", before_steps=bsteps,
                                 before_program_sha256=bsha, candidate_steps="",
                                 candidate_program_sha256="", after_steps=bsteps,
                                 program_sha256=bsha, net_saved=0, selected=0,
                                 root=bl[0][0], source=b["source"], last=bl[-1][0],
                                 lineage=fmt(bl), cpu_seconds="", status="base",
                                 reason="本轮起点（F13 / R27 末态）"))
            out_rows.append(dict(run_id="v17-r29", split="v4-dev", route="F", arm=arm, id=pid,
                                 stratum=strata[pid], stage_order=2, stage_id=arm,
                                 kind="optimizer",
                                 input_refs=(f"{ALIAS}:{bsha}|{arm}@experiments/v17-r29-screen/"
                                             f"{arm}.csv:{csha if d > 0 else 'unobservable'}"),
                                 seed=(SEED + int(digest(pid)[:8], 16)) & 0xFFFFFFFF,
                                 before_steps=bsteps, before_program_sha256=bsha,
                                 candidate_steps=csteps, candidate_program_sha256=csha,
                                 after_steps=asteps, program_sha256=asha, net_saved=d,
                                 selected=int(d > 0), root=nl[0][0],
                                 source=(arm if d > 0 else b["source"]), last=nl[-1][0],
                                 lineage=fmt(nl), cpu_seconds="", status=status, reason=reason))
        arms[arm] = dict(tool=exe, params=params, seed=SEED, saved=saved, wins=wins,
                         ties=ties, by_stratum_saved={g: bs[g] for g in ("independent", "bands", "compact")},
                         by_stratum_wins={g: bw[g] for g in ("independent", "bands", "compact")},
                         time=timing(RUN / f"{arm}.time"), csv_sha256=sha(path))

    by_key = {}
    for r in out_rows:
        by_key.setdefault((r["arm"], r["id"]), []).append(r)
    for rs in by_key.values():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == [1, 2]
        assert int(rs[0]["after_steps"]) == int(rs[1]["before_steps"])
        assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
        assert int(rs[1]["net_saved"]) == int(rs[1]["before_steps"]) - int(rs[1]["after_steps"])
    for a, st in arms.items():
        assert sum(int(r["net_saved"]) for r in out_rows if r["arm"] == a) == st["saved"]

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0]), lineterminator="\n")
        w.writeheader(); w.writerows(out_rows)

    gates = {"dev_required": {"saved": 3, "wins": 2},
             "dev_pass": {a: (st["saved"] >= 3 and st["wins"] >= 2) for a, st in arms.items()}}
    new_kernels = ("single", "pivot")
    summary = {
        "round": "V17 R29",
        "title": "v4-dev 筛 single/pivot 新边界变体（负结果）：均不优于 long 基线",
        "context": {
            "F_base": {"path": "submissions/joint-fresh-score-133345.csv",
                       "sha256": sha(F13), "score": 133345},
            "cohort": {"dev_ids": "experiments/roadmap-cohorts-v4/v4-dev.ids",
                       "sha256": sha(COHORT / "v4-dev.ids"), "n": 24},
            "note": "v4 由 cohorts_v4.py 生成：排除 E1–E3 六份 + v2 + v3（共 228 id）后，按 santa131-v4 分层抽 8/8/8；"
                    "与旧 cohort 0 重叠（脚本断言）。",
            "new_kernels": {
                "reconnect_single": {"binary_sha256": sha(RUN / "tools/reconnect_single"),
                                      "hpp_sha256": sha(ROOT / "research/joint-search/reconnect_single.hpp")},
                "reconnect_pivot": {"binary_sha256": sha(RUN / "tools/reconnect_pivot"),
                                     "hpp_sha256": sha(ROOT / "research/joint-search/reconnect_pivot.hpp")},
                "reconnect_multi": {"binary_sha256": sha(RUN / "tools/reconnect_multi")},
                "reconnect": {"binary_sha256": sha(RUN / "tools/reconnect")},
                "change": "从 reconnect.hpp 复制后仅加一行：single -> style=rng(5)（恒单根）；"
                           "pivot -> style=7+rng(3)（恒 pivot）；mode&8 触发。旧 reconnect.hpp 未改。"
            },
        },
        "arms": arms, "gate": gates,
        "validation": validation,
        "decision": "no new-kernel arm beats long baseline; long 3/2 reaches dev gate exactly but no check/full ran; stop this direction",
        "ledger": {"rows": "docs/reports/v17-r29/rows.csv", "rows_sha256": sha(OUT / "rows.csv"),
                   "rows_count": len(out_rows)},
        "conclusion": ("v4-dev 24 题：long 3/2、multibias 2/1、single 1/1、pivot 2/2；"
                       "两个新边界变体都不优于基线，没有达到筛选价值。"
                       "本轮无 check/full，不产生新归档；v4-check 未用。"),
        "next": "本轮新 kernel 变体为负结果；收益已衰减。可保留 v4-check 供后续，或换其它算法方向。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True); f.write("\n")
    print(json.dumps({"arms": {a: (v["saved"], v["wins"]) for a, v in arms.items()},
                      "gate": gates, "rows": len(out_rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
