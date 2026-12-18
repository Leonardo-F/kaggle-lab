#!/usr/bin/env python3
"""V17 R23: complement of the R19 active set (422 tasks), long seed 604726."""
from __future__ import annotations
import csv, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest, verify  # noqa: E402
from inputs import starts, has_band  # noqa: E402

RUN = ROOT / "experiments/v17-r23-inactive"
OUT = ROOT / "docs/reports/v17-r23"
R21_ROWS = ROOT / "docs/reports/v17-r21/rows.csv"
F10 = ROOT / "submissions/joint-fresh-score-133477.csv"
F11 = ROOT / "submissions/joint-fresh-score-133447.csv"
HBASE = ROOT / "submissions/joint-hybrid-score-133321.csv"
SEED = 604726
PARAMS = ["2600", "17", "7", "5", "2", "9", "520"]
JOBS = 10
STAGE = "long604726"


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


def main() -> None:
    official = {r["id"]: r for r in read_rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = list(official)
    fbase = read_programs(F10); fnew = read_programs(F11); hbase = read_programs(HBASE)
    assert list(fbase) == list(fnew) == list(hbase) == ids
    active = set((ROOT / "experiments/v17-r19-active/active.ids").read_text().split())
    inactive = [k for k in ids if k not in active]
    assert len(active) == 578 and len(inactive) == 422
    assert inactive == sorted((RUN / "inactive.ids").read_text().split())
    iset = set(inactive)

    # base = R21 final state
    r21 = [r for r in read_rows(R21_ROWS) if r["split"] == "full1000" and r["route"] == "F"]
    fb = {}
    for r in r21:
        old = fb.get(r["id"])
        if old is None or int(r["stage_order"]) > int(old["stage_order"]):
            fb[r["id"]] = r
    assert set(fb) == set(ids)
    for pid in ids:
        assert int(fb[pid]["after_steps"]) == len(fbase[pid])
        assert fb[pid]["program_sha256"] == digest(fbase[pid])

    py = json.loads((RUN / "F11.python.json").read_text())
    bi = json.loads((RUN / "F11.bigint.json").read_text())
    assert py["validated"] == 1000 and all(bi[k] == v for k, v in py.items())
    assert py["puzzles_sha256"] == "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
    assert py["submission_sha256"] == sha(F11)
    recomputed = verify(ROOT / "data/puzzles.csv", F11)
    assert all(py[k] == v for k, v in recomputed.items())
    validation = {"csv_sha256": sha(F11), "score": py["score"],
                  "max_steps": py["max_steps"], "validated": 1000,
                  "python_bigint_equal": True,
                  "simulator_sha256": bi["simulator_sha256"]}

    for pid in ids:
        if pid not in iset:  # active tasks are untouched this round
            assert digest(fnew[pid]) == digest(fbase[pid]), pid

    rows = []
    improved = saved = 0
    by_stratum = Counter(); wins_by_stratum = Counter()
    root_counter = Counter(); last_counter = Counter()
    for pid in ids:
        b = fb[pid]; bsteps = int(b["after_steps"]); bsha = b["program_sha256"]
        blineage = parse_lineage(b["lineage"]); asteps = len(fnew[pid]); asha = digest(fnew[pid])
        is_sub = pid in iset
        is_imp = is_sub and asteps < bsteps
        if is_sub:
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
        elif is_sub:
            nl = blineage; status = "unobservable"
            reason = "非活跃集题未严格缩短；run.py 只保留胜者，落选候选不可观察"
            csteps = csha = ""
        else:
            nl = blineage; status = "base"; csteps = csha = ""
            reason = "R19 活跃集题（578），本轮未分配搜索预算，保留 F10"
        root_counter[nl[0][0]] += 1; last_counter[nl[-1][0]] += 1
        rows.append(dict(run_id="v17-r23", split="full1000", route="F", arm="R23-inactive",
                         id=pid, stratum=strata[pid], stage_order=1, stage_id="base",
                         kind="base", input_refs=f"F10@submissions/joint-fresh-score-133477.csv:{bsha}",
                         seed="", before_steps=bsteps, before_program_sha256=bsha,
                         candidate_steps="", candidate_program_sha256="",
                         after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                         root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                         lineage=fmt(blineage), cpu_seconds="", status="base",
                         reason="本轮起点（F10 / R21 末态）"))
        if is_sub:
            rows.append(dict(run_id="v17-r23", split="full1000", route="F", arm="R23-inactive",
                             id=pid, stratum=strata[pid], stage_order=2, stage_id=STAGE,
                             kind="optimizer",
                             input_refs=(f"F10@submissions/joint-fresh-score-133477.csv:{bsha}|"
                                         f"{STAGE}@experiments/v17-r23-inactive/F11.csv:"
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
        "subset_tasks": len(inactive), "complement_tasks": len(active),
        "subset_saved": saved, "subset_wins": improved,
        "subset_rate": {"saved_per_task": round(saved / len(inactive), 4),
                        "win_rate": round(improved / len(inactive), 4)},
        "by_stratum_of_subset": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
        "wins_by_stratum_of_subset": {g: wins_by_stratum[g] for g in ("independent", "bands", "compact")},
        "roots_after": dict(root_counter.most_common()),
        "last_after": dict(last_counter.most_common()),
        "criterion": "R19 活跃集（R04–R17 六轮严格改善>=2次，578题）的补集；"
                     "这些题在 R04–R17 中严格改善次数<2，且 R19 未分配搜索预算",
    }
    by_key = {}
    for r in rows:
        by_key.setdefault(r["id"], []).append(r)
    assert len(by_key) == 1000
    for pid, rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        if pid in iset:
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
        "round": "V17 R23",
        "title": "非活跃题聚焦：只优化 R19 活跃集之外的 422 题（long seed 604726），F 133,477→133,447（−30/23）",
        "hypothesis": "R19 的 active 578 收益低于全量（0.118 步/题 vs R17 0.222）；反向假设：被排除的 422 题"
                      "（R04–R17 严格改善<2 次）可能有低垂果实。",
        "result": "假设未成立：422 题仅 +30/23（0.071 步/题、5.45% 胜率），比 active 578 的 0.118/9.17% 还低，"
                  "也低于 R21 全量的 0.096/7.3%。活跃/非活跃两类子集在 R19 后都低于全量，"
                  "说明按历史改善次数挑选子集没有正收益。",
        "config": {"tool": "research/joint-search/reconnect", "binary_sha256": sha(RUN / "tools/reconnect"),
                   "seed": SEED, "params": PARAMS, "jobs": JOBS,
                   "ids_file": "experiments/v17-r23-inactive/inactive.ids",
                   "ids_sha256": sha(RUN / "inactive.ids"),
                   "note": "long 配置（R09）换 seed 604726；--ids 只优化 R19 活跃集的补集 422 题，"
                           "578 个 active 题保持 F10。"},
        "inputs": {"F10": {"path": "submissions/joint-fresh-score-133477.csv", "sha256": sha(F10),
                         "score": accounting["base"]},
                   "H11_before": {"path": "submissions/joint-hybrid-score-133321.csv",
                                 "sha256": sha(HBASE), "score": 133321}},
        "outputs": {"F": {"path": "submissions/joint-fresh-score-133447.csv",
                         "source_path": "experiments/v17-r23-inactive/F11.csv",
                         "sha256": sha(F11), "score": accounting["after"],
                         "max_steps": max(len(v) for v in fnew.values())}},
        "validation": validation, "accounting": accounting,
        "cumulative": {
            "F": {"F0": 137137, "current": accounting["after"],
                  "total_saved": 137137 - accounting["after"],
                  "gap_to_131000": accounting["after"] - 131000,
                  "breakdown": {"R04": 1807, "R06": 495, "R09": 499, "R11": 304,
                                "R14": 169, "R17": 222, "R19": 68, "R21": 96, "R23": saved}},
            "H": {"current": 133321, "gap_to_131000": 2321, "total_saved": 3139},
        },
        "timings": parse_time(RUN / "F11.time"),
        "cross_line_diagnostics": {
            "F_strictly_shorter": len(fwins), "H_strictly_shorter": len(hwins),
            "ties": 1000 - len(fwins) - len(hwins), "envelope_score": envelope,
            "note": "仅诊断；R24 做 F11→H11 逐题融合。"},
        "ledger": {"rows": "docs/reports/v17-r23/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows),
                   "note": "1,000 个 base 行 + 422 个 inactive optimizer 行；578 个 active 题只有 status=base 的行"
                           "（未分配预算），保留 F10；inactive.ids = R19 active.ids 的补集（脚本断言）。"},
        "conclusion": (f"非活跃题聚焦未兑现：422 题只省 {saved} 步（{improved} 题），"
                       f"0.071 步/题 < active 578 的 0.118；R04→R23 累计 F −{137137 - accounting['after']}，"
                       f"距 131,000 差 {accounting['after'] - 131000}；H 133,321。"),
        "next": "R24：F11 融合进 H11；之后回到全量 new-seed（R25 已启动），不再按历史改善次数切子集。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True); f.write("\n")
    print(json.dumps({"accounting": accounting, "timings": summary["timings"],
                      "cross": summary["cross_line_diagnostics"], "validation": validation},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
