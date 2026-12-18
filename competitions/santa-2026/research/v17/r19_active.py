#!/usr/bin/env python3
"""V17 R19: active-subset focused long run on the 578 tasks improved >=2 times."""
from __future__ import annotations
import csv, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest, verify  # noqa: E402
from inputs import starts, has_band  # noqa: E402

RUN = ROOT / "experiments/v17-r19-active"
OUT = ROOT / "docs/reports/v17-r19"
R17_ROWS = ROOT / "docs/reports/v17-r17/rows.csv"
F8 = ROOT / "submissions/joint-fresh-score-133641.csv"
F9 = ROOT / "submissions/joint-fresh-score-133573.csv"
HBASE = ROOT / "submissions/joint-hybrid-score-133463.csv"
SEED = 604725
PARAMS = ["2600", "17", "7", "5", "2", "9", "520"]
JOBS = 10
STAGE = "long604725"
HIST = ["R04", "R06", "R09", "R11", "R14", "R17"]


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


def child_seed(pid: str) -> int:
    return (SEED + int(digest(pid)[:8], 16)) & 0xFFFFFFFF


def parse_time(path: Path) -> dict:
    out = {}
    for line in path.read_text().splitlines():
        b = line.split()
        if len(b) == 2 and b[0] in ("real", "user", "sys"):
            out[b[0]] = float(b[1])
    assert set(out) == {"real", "user", "sys"}, (path, out)
    return out


def active_set() -> tuple[list[str], Counter]:
    paths = {"R04": "v17-r04", "R06": "v17-r06", "R09": "v17-r09",
             "R11": "v17-r11", "R14": "v17-r14", "R17": "v17-r17"}
    cnt = Counter()
    for rnd, old in paths.items():
        for r in read_rows(ROOT / f"docs/reports/{old}/rows.csv"):
            if r["route"] != "F" or r["stage_order"] != "2" or r["selected"] != "1":
                continue
            if rnd == "R11" and r["split"] != "full1000":
                continue
            cnt[r["id"]] += 1
    return sorted(k for k, v in cnt.items() if v >= 2), cnt


def main() -> None:
    official = {r["id"]: r for r in read_rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = list(official)
    fbase = read_programs(F8); fnew = read_programs(F9); hbase = read_programs(HBASE)
    assert list(fbase) == list(fnew) == list(hbase) == ids
    active, cnt = active_set()
    assert active == sorted((RUN / "active.ids").read_text().split())
    assert len(active) == 578
    aset = set(active)

    r17 = [r for r in read_rows(R17_ROWS) if r["split"] == "full1000" and r["route"] == "F"]
    fb = {r["id"]: r for r in r17 if r["stage_order"] == "2"}
    for pid in ids:
        assert int(fb[pid]["after_steps"]) == len(fbase[pid])
        assert fb[pid]["program_sha256"] == digest(fbase[pid])

    py = json.loads((RUN / "F9.python.json").read_text())
    bi = json.loads((RUN / "F9.bigint.json").read_text())
    assert py["validated"] == 1000 and all(bi[k] == v for k, v in py.items())
    assert py["puzzles_sha256"] == "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
    assert py["submission_sha256"] == sha(F9)
    recomputed = verify(ROOT / "data/puzzles.csv", F9)
    assert all(py[k] == v for k, v in recomputed.items())
    validation = {"csv_sha256": sha(F9), "score": py["score"],
                  "max_steps": py["max_steps"], "validated": 1000,
                  "python_bigint_equal": True,
                  "simulator_sha256": bi["simulator_sha256"]}

    # inactive tasks must equal F8 exactly
    for pid in ids:
        if pid not in aset:
            assert digest(fnew[pid]) == digest(fbase[pid]), pid

    rows = []
    improved = saved = 0
    by_stratum = Counter(); wins_by_stratum = Counter()
    root_counter = Counter(); last_counter = Counter()
    for pid in ids:
        b = fb[pid]; bsteps = int(b["after_steps"]); bsha = b["program_sha256"]
        blineage = parse_lineage(b["lineage"]); asteps = len(fnew[pid]); asha = digest(fnew[pid])
        is_active = pid in aset
        is_imp = is_active and asteps < bsteps
        if is_active:
            assert asteps <= bsteps
        else:
            assert asteps == bsteps and asha == bsha
        if is_imp:
            nl = blineage + [(STAGE, asteps)]
            improved += 1; saved += bsteps - asteps
            by_stratum[strata[pid]] += bsteps - asteps
            wins_by_stratum[strata[pid]] += 1
            status = "selected"; reason = f"{STAGE} 严格缩短 {bsteps - asteps} 步"
            csteps, csha = asteps, asha
        elif is_active:
            nl = blineage; status = "unobservable"
            reason = "活跃题未严格缩短；run.py 只保留胜者，落选候选不可观察"
            csteps = csha = ""
        else:
            nl = blineage; status = "excluded"
            reason = "非活跃题（历史严格改善 <2 次），本轮未分配搜索预算"
            csteps = csha = ""
        root_counter[nl[0][0]] += 1; last_counter[nl[-1][0]] += 1
        rows.append(dict(run_id="v17-r19", split="full1000", route="F", arm="R19-active",
                         id=pid, stratum=strata[pid], stage_order=1, stage_id="base",
                         kind="base", input_refs=f"F8@submissions/joint-fresh-score-133641.csv:{bsha}",
                         seed="", before_steps=bsteps, before_program_sha256=bsha,
                         candidate_steps="", candidate_program_sha256="",
                         after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                         root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                         lineage=fmt(blineage), cpu_seconds="", status="base",
                         reason="本轮起点（F8 / R17 末态）"))
        if is_active:
            rows.append(dict(run_id="v17-r19", split="full1000", route="F", arm="R19-active",
                             id=pid, stratum=strata[pid], stage_order=2, stage_id=STAGE,
                             kind="optimizer",
                             input_refs=(f"F8@submissions/joint-fresh-score-133641.csv:{bsha}|"
                                         f"{STAGE}@experiments/v17-r19-active/F9.csv:"
                                         f"{asha if is_imp else 'unobservable'}"),
                             seed=child_seed(pid), before_steps=bsteps,
                             before_program_sha256=bsha, candidate_steps=csteps,
                             candidate_program_sha256=csha, after_steps=asteps,
                             program_sha256=asha, net_saved=bsteps - asteps,
                             selected=int(is_imp), root=nl[0][0],
                             source=(STAGE if is_imp else b["source"]), last=nl[-1][0],
                             lineage=fmt(nl), cpu_seconds="", status=status, reason=reason))

    accounting = {
        "base": sum(len(fbase[k]) for k in ids), "after": sum(len(fnew[k]) for k in ids),
        "optimizer_saved": saved, "optimizer_wins": improved,
        "active_tasks": len(active), "inactive_tasks": 1000 - len(active),
        "active_saved": saved, "active_wins": improved,
        "active_rate": {"saved_per_task": round(saved / len(active), 4),
                        "win_rate": round(improved / len(active), 4)},
        "by_stratum_of_active": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
        "wins_by_stratum_of_active": {g: wins_by_stratum[g] for g in ("independent", "bands", "compact")},
        "roots_after": dict(root_counter.most_common()),
        "last_after": dict(last_counter.most_common()),
        "criterion": "在 R04/R06/R09/R11/R14/R17 六轮 F optimizer 中严格改善 >=2 次（按 id 计）",
    }
    # invariants
    by_key = {}
    for r in rows:
        by_key.setdefault(r["id"], []).append(r)
    assert len(by_key) == 1000
    for pid, rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        if pid in aset:
            assert [int(r["stage_order"]) for r in rs] == [1, 2]
            assert int(rs[0]["after_steps"]) == int(rs[1]["before_steps"])
            assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
            assert int(rs[1]["net_saved"]) == int(rs[1]["before_steps"]) - int(rs[1]["after_steps"])
            assert int(rs[1]["selected"]) == int(int(rs[1]["net_saved"]) > 0)
        else:
            assert [int(r["stage_order"]) for r in rs] == [1]
        assert rs[-1]["program_sha256"] == digest(fnew[pid])
        assert int(rs[-1]["after_steps"]) == len(fnew[pid])
    assert sum(int(r["net_saved"]) for r in rows) == accounting["base"] - accounting["after"]

    fwins = [k for k in ids if len(fnew[k]) < len(hbase[k])]
    hwins = [k for k in ids if len(hbase[k]) < len(fnew[k])]
    envelope = sum(min(len(fnew[k]), len(hbase[k])) for k in ids)
    fresh_roots = {parse_lineage(fb[k]["lineage"])[0][0] for k in ids}
    for r in rows:
        assert r["root"] in fresh_roots

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader(); w.writerows(rows)

    summary = {
        "round": "V17 R19",
        "title": "活跃题聚焦：只优化历史>=2次改善的 578 题（long seed 604725），F 133,641→133,573（−68/53）",
        "hypothesis": "R14/R17 的收益高度集中在历史多次改善的题上（按最终六轮 578 集，R14 136 胜中 128、R17 157 胜中 143 在活跃集）；"
                      "若用 --ids 只跑这 578 题，应约用 58% 算力拿到 ~90% 收益。",
        "result": "假设未成立：578 题仅 +68/53（每活跃题 0.118 步 / 0.092 胜），低于 R17 全量的"
                  "222/1000（0.222 步 / 0.157 胜）。活跃题已被过度开采，收益反而低于平均水平；"
                  "总收益 68 仅为 R17 222 的 30.6%，单位 CPU 收益 0.00655 步/s 也低于 R17 0.00876、R14 0.01115。",
        "config": {"tool": "research/joint-search/reconnect", "binary_sha256": sha(RUN / "tools/reconnect"),
                   "seed": SEED, "params": PARAMS, "jobs": JOBS,
                   "ids_file": "experiments/v17-r19-active/active.ids",
                   "ids_sha256": sha(RUN / "active.ids"),
                   "note": "long 配置（R09）换 seed 604725；--ids 只优化 578 个活跃题，其余 422 题保持 F8。"},
        "inputs": {"F8": {"path": "submissions/joint-fresh-score-133641.csv", "sha256": sha(F8),
                         "score": accounting["base"]},
                   "H9_before": {"path": "submissions/joint-hybrid-score-133463.csv",
                                 "sha256": sha(HBASE), "score": 133463}},
        "outputs": {"F": {"path": "submissions/joint-fresh-score-133573.csv",
                         "source_path": "experiments/v17-r19-active/F9.csv",
                         "sha256": sha(F9), "score": accounting["after"],
                         "max_steps": max(len(v) for v in fnew.values())}},
        "validation": validation, "accounting": accounting,
        "cumulative": {
            "F": {"F0": 137137, "current": accounting["after"],
                  "total_saved": 137137 - accounting["after"],
                  "gap_to_131000": accounting["after"] - 131000,
                  "breakdown": {"R04": 1807, "R06": 495, "R09": 499, "R11": 304,
                                "R14": 169, "R17": 222, "R19": saved}},
            "H": {"current": 133463, "gap_to_131000": 2463, "total_saved": 2997},
        },
        "timings": parse_time(RUN / "F9.time"),
        "cross_line_diagnostics": {
            "F_strictly_shorter": len(fwins), "H_strictly_shorter": len(hwins),
            "ties": 1000 - len(fwins) - len(hwins), "envelope_score": envelope,
            "note": "仅诊断；R20 做 F9→H9 逐题融合。"},
        "ledger": {"rows": "docs/reports/v17-r19/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows),
                   "note": "1,000 个 base 行 + 578 个活跃题 optimizer 行；422 个非活跃题只有 status=base 的 base 行（无独立 excluded 行），保留 F8；"
                           "active.ids 由 r19_active.py active_set() 从 R04–R17 F 台账重算并断言 578 题。"},
        "conclusion": (f"活跃题聚焦未兑现预期：578 题只省 {saved} 步（{improved} 题），"
                       f"活跃题均 0.118 步/题 < 全量 0.222 步/题；R04→R19 累计 F −{137137 - accounting['after']}，"
                       f"距 131,000 差 {accounting['after'] - 131000}；H 133,463。"),
        "next": "R20：F9 融合进 H9；之后放弃活跃题聚焦（已被过度开采），回到全量或反向尝试 inactive 422 题。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True); f.write("\n")
    print(json.dumps({"accounting": accounting, "timings": summary["timings"],
                      "cross": summary["cross_line_diagnostics"], "validation": validation},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
