#!/usr/bin/env python3
"""V17 R16: v3-dev/v3-check screen (disjoint cohort) with reconnect configs and
the new multi-root-biased reconnect_multi kernel.

Reads experiments/v17-r16-screen outputs and R14 F chain; writes
docs/reports/v17-r16/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r16_screen.py
"""
from __future__ import annotations
import csv, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest  # noqa: E402
from inputs import starts, has_band  # noqa: E402

RUN = ROOT / "experiments/v17-r16-screen"
OUT = ROOT / "docs/reports/v17-r16"
COHORT = ROOT / "experiments/roadmap-cohorts-v3"
R14_ROWS = ROOT / "docs/reports/v17-r14/rows.csv"
FBASE = ROOT / "submissions/joint-fresh-score-133863.csv"
ALIAS = "F7@submissions/joint-fresh-score-133863.csv"

DEV = [
    ("long", "reconnect", 604724, [2600, 17, 7, 5, 2, 9, 520]),
    ("slack4", "reconnect", 604724, [2600, 17, 7, 5, 4, 9, 520]),
    ("slack6", "reconnect", 604724, [2600, 17, 7, 5, 6, 9, 520]),
    ("slack8", "reconnect", 604724, [2600, 17, 7, 5, 8, 9, 520]),
    ("restart1000", "reconnect", 604724, [2600, 17, 7, 5, 2, 9, 1000]),
    ("multibias", "reconnect_multi", 604724, [2600, 17, 15, 5, 2, 9, 520]),
    ("multibias-roots8", "reconnect_multi", 604724, [2600, 17, 15, 8, 2, 9, 520]),
]
CHECKS = [
    ("multibias", "reconnect_multi", 604724, [2600, 17, 15, 5, 2, 9, 520]),
    ("slack8", "reconnect", 604724, [2600, 17, 7, 5, 8, 9, 520]),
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


def child_seed(seed: int, pid: str) -> int:
    return (seed + int(digest(pid)[:8], 16)) & 0xFFFFFFFF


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
    dev_ids = (COHORT / "v3-dev.ids").read_text().split()
    check_ids = (COHORT / "v3-check.ids").read_text().split()
    assert len(dev_ids) == len(set(dev_ids)) == 24
    assert len(check_ids) == len(set(check_ids)) == 24
    assert not (set(dev_ids) & set(check_ids))
    old = set()
    for p in (ROOT / "experiments/roadmap-cohorts-v1").glob("*.ids"):
        old |= set(p.read_text().split())
    for p in (ROOT / "experiments/roadmap-cohorts-v2").glob("*.ids"):
        old |= set(p.read_text().split())
    assert not ((set(dev_ids) | set(check_ids)) & old)

    base_prog = read_programs(FBASE)
    state = {r["id"]: r for r in read_rows(R14_ROWS)
             if r["route"] == "F" and r["stage_order"] == "2"}
    for pid in dev_ids + check_ids:
        assert int(state[pid]["after_steps"]) == len(base_prog[pid])
        assert state[pid]["program_sha256"] == digest(base_prog[pid])

    rows = []
    arms_summary = {"dev": {}, "check": {}}
    validation = {}

    def run_arm(split, arm, tool, seed, params, ids, path, out_path, stage_token):
        prog = read_programs(path)
        assert set(prog) == set(base_prog)
        py = json.loads((RUN / f"{out_path.stem}.python.json").read_text())
        bi = json.loads((RUN / f"{out_path.stem}.bigint.json").read_text())
        assert py["validated"] == 1000 and all(bi[k] == v for k, v in py.items())
        assert py["submission_sha256"] == sha(path)
        validation[f"{split}/{arm}"] = {"score": py["score"], "max_steps": py["max_steps"],
                                        "csv_sha256": py["submission_sha256"]}
        saved = wins = ties = 0
        bs = Counter(); bw = Counter(); total = 0
        for pid in ids:
            before = base_prog[pid]; after = prog[pid]
            assert len(after) <= len(before)
            d = len(before) - len(after); total += len(after); saved += d
            b = state[pid]; bsteps = int(b["after_steps"]); bsha = b["program_sha256"]
            blineage = parse_lineage(b["lineage"])
            improved = d > 0
            if improved:
                wins += 1; nl = blineage + [(stage_token, len(after))]
                status, reason = "selected", f"{stage_token} 严格缩短 {d} 步"
                csteps, csha = len(after), digest(after)
                bs[strata[pid]] += d; bw[strata[pid]] += 1
            else:
                ties += 1; nl = blineage; status = "unobservable"
                reason = "未严格缩短；输出保留 baseline，候选不可观察"; csteps = csha = ""
            rows.append(dict(run_id="v17-r16", split=split, route="F", arm=arm, id=pid,
                             stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                             input_refs=f"{ALIAS}:{bsha}", seed="",
                             before_steps=bsteps, before_program_sha256=bsha,
                             candidate_steps="", candidate_program_sha256="",
                             after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                             root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                             lineage=fmt(blineage), cpu_seconds="", status="base",
                             reason="本轮起点（F7 / R14 末态）"))
            rows.append(dict(run_id="v17-r16", split=split, route="F", arm=arm, id=pid,
                             stratum=strata[pid], stage_order=2, stage_id=stage_token,
                             kind="optimizer",
                             input_refs=(f"{ALIAS}:{bsha}|{stage_token}@experiments/v17-r16-screen/"
                                         f"{out_path.name}:{csha if improved else 'unobservable'}"),
                             seed=child_seed(seed, pid),
                             before_steps=bsteps, before_program_sha256=bsha,
                             candidate_steps=csteps, candidate_program_sha256=csha,
                             after_steps=len(after), program_sha256=digest(after),
                             net_saved=d, selected=int(improved), root=nl[0][0],
                             source=(stage_token if improved else b["source"]),
                             last=nl[-1][0], lineage=fmt(nl), cpu_seconds="",
                             status=status, reason=reason))
        arms_summary[split][arm] = dict(
            tool=tool, seed=seed, params=params, saved=saved, wins=wins, ties=ties,
            losses=0, total_steps=total,
            by_stratum_saved={g: bs[g] for g in ("independent", "bands", "compact")},
            by_stratum_wins={g: bw[g] for g in ("independent", "bands", "compact")},
            time=read_time(RUN / f"{out_path.stem}.time"),
            csv_sha256=sha(path))

    for arm, tool, seed, params in DEV:
        run_arm("dev", arm, tool, seed, params, dev_ids, RUN / f"{arm}.csv",
                RUN / f"{arm}.csv", arm)
    for arm, tool, seed, params in CHECKS:
        run_arm("check", arm, tool, seed, params, check_ids, RUN / f"check-{arm}.csv",
                RUN / f"check-{arm}.csv", arm)

    by_key = {}
    for r in rows:
        by_key.setdefault((r["split"], r["arm"], r["id"]), []).append(r)
    for key, rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == [1, 2]
        assert int(rs[0]["after_steps"]) == int(rs[1]["before_steps"])
        assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
        assert int(rs[1]["net_saved"]) == int(rs[1]["before_steps"]) - int(rs[1]["after_steps"])
        assert int(rs[1]["selected"]) == int(int(rs[1]["net_saved"]) > 0)
    for split in ("dev", "check"):
        for arm, st in arms_summary[split].items():
            assert sum(int(r["net_saved"]) for r in rows
                       if r["split"] == split and r["arm"] == arm) == st["saved"]

    dev_winner = max(arms_summary["dev"], key=lambda a: (arms_summary["dev"][a]["saved"],
                                                          arms_summary["dev"][a]["wins"]))
    assert dev_winner == "multibias"
    gate = {}
    for line in ("multibias", "slack8"):
        d = arms_summary["dev"][line]; c = arms_summary["check"][line]
        gate[line] = {"dev_saved": d["saved"], "dev_wins": d["wins"],
                      "check_saved": c["saved"], "check_wins": c["wins"],
                      "both_pass": (d["saved"] >= 3 and d["wins"] >= 2 and
                                    c["saved"] >= 3 and c["wins"] >= 2)}
    assert gate["multibias"]["both_pass"] and gate["slack8"]["both_pass"]

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader(); w.writerows(rows)

    summary = {
        "round": "V17 R16",
        "title": "真正互斥 v3-dev/check 上筛选 reconnect 新配置：multibias（多根偏置 kernel）双批通过",
        "context": {
            "F_base": {"path": "submissions/joint-fresh-score-133863.csv",
                       "sha256": sha(FBASE), "score": 133863},
            "cohorts": {
                "dev": {"file": "experiments/roadmap-cohorts-v3/v3-dev.ids",
                        "sha256": sha(COHORT / "v3-dev.ids"), "n": 24},
                "check": {"file": "experiments/roadmap-cohorts-v3/v3-check.ids",
                          "sha256": sha(COHORT / "v3-check.ids"), "n": 24},
                "note": "v3 由 cohorts_v3.py 生成：显式排除 E1-E3 六份 cohort 与 v2 的并集后再按 santa131-v3 hash 分 8/8/8；"
                        "与旧 cohort 0 重叠（脚本断言）。",
            },
            "new_kernel": "research/joint-search/reconnect_multi.{cpp,hpp} 为 reconnect 的独立副本，仅增加："
                          "mode&8 时 style=5+rng(2)（强制多根边界）。原 reconnect 源文件未改。",
            "kernels": {
                "reconnect_binary_sha256": sha(RUN / "tools/reconnect"),
                "reconnect_multi_binary_sha256": sha(RUN / "tools/reconnect_multi"),
                "reconnect_multi_hpp_sha256": sha(ROOT / "research/joint-search/reconnect_multi.hpp"),
                "reconnect_multi_cpp_sha256": sha(ROOT / "research/joint-search/reconnect_multi.cpp"),
                "reconnect_original_hpp_sha256": sha(ROOT / "research/joint-search/reconnect.hpp"),
            },
        },
        "dev": arms_summary["dev"],
        "check": arms_summary["check"],
        "gate": gate,
        "dev_winner": dev_winner,
        "validation": validation,
        "decision": "both multibias and slack8 pass dev/check; chosen multibias (dev 10/6 > slack8 8/7; check 6/3 > 3/2)",
        "ledger": {"rows": "docs/reports/v17-r16/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows)},
        "next": "R17：multibias 扩到千题（F7=133,863 起点），随后 R18 做 F8→H8 融合。",
    }
    summary["conclusion"] = (
        f"v3-dev 7 臂：long {arms_summary['dev']['long']['saved']}/"
        f"{arms_summary['dev']['long']['wins']}，slack8 {arms_summary['dev']['slack8']['saved']}/"
        f"{arms_summary['dev']['slack8']['wins']}，multibias {arms_summary['dev']['multibias']['saved']}/"
        f"{arms_summary['dev']['multibias']['wins']}（最高）；check multibias "
        f"{arms_summary['check']['multibias']['saved']}/{arms_summary['check']['multibias']['wins']}、"
        f"slack8 {arms_summary['check']['slack8']['saved']}/{arms_summary['check']['slack8']['wins']}。"
        "multibias 双批通过，列 R17 扩样候选；slack8 也过门槛但较弱，保留为备选。")
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"gate": gate, "dev": {a: (v["saved"], v["wins"]) for a, v in arms_summary["dev"].items()},
                      "check": {a: (v["saved"], v["wins"]) for a, v in arms_summary["check"].items()},
                      "rows": len(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
