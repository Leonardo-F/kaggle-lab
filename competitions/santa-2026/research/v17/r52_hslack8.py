#!/usr/bin/env python3
"""V17 R52: direct H-line multibias (seed 604750), H36=132,517 → H37=132,510."""
from __future__ import annotations
import csv, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research" / "joint-search"))
from run import digest, verify  # noqa: E402
from inputs import starts, has_band  # noqa: E402

RUN = ROOT / "experiments/v17-r52-hslack8"
OUT = ROOT / "docs/reports/v17-r52"
R51_ROWS = ROOT / "docs/reports/v17-r51/rows.csv"
HBASE = ROOT / "submissions/joint-hybrid-score-132510.csv"
HNEW = ROOT / "submissions/joint-hybrid-score-132493.csv"
F13 = ROOT / "submissions/joint-fresh-score-133345.csv"
SEED = 604751
PARAMS = ["2600", "17", "7", "5", "8", "9", "520"]
JOBS = 10
STAGE = "slack8"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_rows(p: Path) -> list[dict]:
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def read_programs(p: Path) -> dict[str, list]:
    with p.open(newline="") as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def parse_lineage(s: str) -> list[tuple[str, int]]:
    return [(t.rsplit("=", 1)[0], int(t.rsplit("=", 1)[1])) for t in s.split(">")]


def fmt(lin: list[tuple[str, int]]) -> str:
    return ">".join(f"{a}={b}" for a, b in lin)


def parse_time(p: Path) -> dict:
    out = {}
    for line in p.read_text().splitlines():
        b = line.split()
        if len(b) == 2 and b[0] in ("real", "user", "sys"):
            out[b[0]] = float(b[1])
    return out


def main() -> None:
    official = {r["id"]: r for r in read_rows(ROOT / "data/puzzles.csv")}
    strata = {k: ("independent" if starts(r) > 40 else "bands" if has_band(r) else "compact")
              for k, r in official.items()}
    ids = list(official)
    hbase = read_programs(HBASE); hnew = read_programs(HNEW); f13 = read_programs(F13)
    assert list(hbase) == list(hnew) == list(f13) == ids

    old_rows = read_rows(R51_ROWS)
    by_key = {}
    for r in old_rows:
        by_key.setdefault((r["route"], r["id"]), []).append(r)
    assert len(by_key) == 1000
    last = {}
    for pid in ids:
        rs = sorted(by_key[("H", pid)], key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == list(range(1, 34))
        last[pid] = rs[-1]
        assert int(rs[-1]["after_steps"]) == len(hbase[pid])
        assert rs[-1]["program_sha256"] == digest(hbase[pid])

    py = json.loads((RUN / "H37.python.json").read_text())
    bi = json.loads((RUN / "H37.bigint.json").read_text())
    assert py["validated"] == 1000 and all(bi[k] == v for k, v in py.items())
    assert py["puzzles_sha256"] == "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428"
    assert py["submission_sha256"] == sha(HNEW)
    rec = verify(ROOT / "data/puzzles.csv", HNEW)
    assert all(py[k] == v for k, v in rec.items())
    validation = {"csv_sha256": sha(HNEW), "score": py["score"],
                  "max_steps": py["max_steps"], "validated": 1000,
                  "python_bigint_equal": True,
                  "simulator_sha256": bi["simulator_sha256"]}

    new_rows = []
    saved = wins = 0
    by_stratum = Counter(); wins_by_stratum = Counter()
    root_counter = Counter(); last_counter = Counter()
    for pid in ids:
        b = last[pid]; bsteps = int(b["after_steps"]); bsha = b["program_sha256"]
        bl = parse_lineage(b["lineage"]); asteps = len(hnew[pid]); asha = digest(hnew[pid])
        assert asteps <= bsteps
        imp = asteps < bsteps
        if imp:
            nl = bl + [(STAGE, asteps)]; saved += bsteps - asteps; wins += 1
            by_stratum[strata[pid]] += bsteps - asteps; wins_by_stratum[strata[pid]] += 1
            status = "selected"; reason = f"{STAGE} 严格缩短 {bsteps - asteps} 步"; csteps, csha = asteps, asha
        else:
            assert asha == bsha
            nl = bl; status = "unobservable"; reason = "未严格缩短；run.py 只保留胜者，落选候选不可观察"
            csteps = csha = ""
        assert all(x[1] > y[1] for x, y in zip(nl, nl[1:]))
        root_counter[nl[0][0]] += 1; last_counter[nl[-1][0]] += 1
        new_rows.append(dict(run_id="v17-r52", split="full1000", route="H", arm="R33-hmulti",
                             id=pid, stratum=strata[pid], stage_order=34, stage_id=STAGE,
                             kind="optimizer",
                             input_refs=(f"H36@submissions/joint-hybrid-score-132510.csv:{bsha}|"
                                         f"{STAGE}@experiments/v17-r52-hslack8/H37.csv:"
                                         f"{asha if imp else 'unobservable'}"),
                             seed=(SEED + int(digest(pid)[:8], 16)) & 0xFFFFFFFF,
                             before_steps=bsteps, before_program_sha256=bsha,
                             candidate_steps=csteps, candidate_program_sha256=csha,
                             after_steps=asteps, program_sha256=asha,
                             net_saved=bsteps - asteps, selected=int(imp),
                             root=nl[0][0], source=(STAGE if imp else b["source"]),
                             last=nl[-1][0], lineage=fmt(nl), cpu_seconds="",
                             status=status, reason=reason))

    all_rows = old_rows + new_rows
    by_key = {}
    for r in all_rows:
        by_key.setdefault((r["route"], r["id"]), []).append(r)
    for pid in ids:
        rs = sorted(by_key[("H", pid)], key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == list(range(1, 35))
        for a, b in zip(rs, rs[1:]):
            assert int(a["after_steps"]) == int(b["before_steps"])
            assert a["program_sha256"] == b["before_program_sha256"]
        assert int(rs[-1]["after_steps"]) == len(hnew[pid])
        assert rs[-1]["program_sha256"] == digest(hnew[pid])
    assert sum(int(r["net_saved"]) for r in new_rows) == saved

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0]), lineterminator="\n")
        w.writeheader(); w.writerows(all_rows)

    fwins = sum(len(f13[k]) < len(hnew[k]) for k in ids)
    hwins = sum(len(hnew[k]) < len(f13[k]) for k in ids)
    env = sum(min(len(f13[k]), len(hnew[k])) for k in ids)
    summary = {
        "round": "V17 R52",
        "title": "H 线 direct slack8（seed 604751）：H 132,510→132,493",
        "hypothesis": "H 线 direct multibias 二十轮 −71/…/−7（R32–R51，近零）；改跑 slack8（slack=8；R16 在 F 线 v3 dev/check 曾过门槛）看是否更好？",
        "config": {"tool": "research/joint-search/reconnect",
                   "binary_sha256": sha(RUN / "tools/reconnect"),
                   "manifest": json.loads((RUN / "tools/reconnect.json").read_text()),
                   "seed": SEED, "params": PARAMS, "jobs": JOBS,
                   "note": "slack8 配置（2600 17 7 5 8 9 520，reconnect）换 seed 604751；--input 是 H36=132,510（H 线直接优化，非 F、非融合）。"},
        "inputs": {"H36": {"path": "submissions/joint-hybrid-score-132510.csv",
                          "sha256": sha(HBASE), "score": 132510},
                   "F13_untouched": {"path": "submissions/joint-fresh-score-133345.csv",
                                     "sha256": sha(F13), "score": 133345}},
        "outputs": {"H": {"path": "submissions/joint-hybrid-score-132493.csv",
                         "source_path": "experiments/v17-r52-hslack8/H37.csv",
                         "sha256": sha(HNEW), "score": 132493,
                         "max_steps": max(len(v) for v in hnew.values())}},
        "validation": validation,
        "accounting": {"base": sum(len(hbase[k]) for k in ids),
                       "after": sum(len(hnew[k]) for k in ids),
                       "optimizer_saved": saved, "optimizer_wins": wins,
                       "by_stratum": {g: by_stratum[g] for g in ("independent", "bands", "compact")},
                       "wins_by_stratum": {g: wins_by_stratum[g] for g in ("independent", "bands", "compact")},
                       "roots_after": dict(root_counter.most_common()),
                       "last_after": dict(last_counter.most_common())},
        "cumulative": {"F": {"F0": 137137, "current": 133345, "total_saved": 3792,
                              "gap_to_131000": 2345},
                       "H": {"H0": 136460, "current": 132493, "total_saved": 3967,
                              "gap_to_131000": 1493,
                              "breakdown": {"R04_optimizer": 1334, "R05_fusion": 154,
                                            "R06_optimizer": 428, "R07_fusion": 41,
                                            "R09_optimizer": 415, "R10_fusion": 49,
                                            "R12_fusion": 247, "R15_fusion": 148,
                                            "R18_fusion": 181, "R20_fusion": 58,
                                            "R22_fusion": 84, "R24_fusion": 26,
                                            "R26_fusion": 34, "R28_fusion": 57,
                                            "R30_optimizer": 63, "R31_optimizer": 48, "R32_optimizer": 71, "R33_optimizer": 47, "R34_optimizer": 52, "R35_optimizer": 45, "R36_optimizer": 33, "R37_optimizer": 26, "R38_optimizer": 32, "R39_optimizer": 21, "R40_optimizer": 37, "R41_optimizer": 27, "R42_optimizer": 19, "R43_optimizer": 32, "R44_optimizer": 29, "R45_optimizer": 18, "R46_optimizer": 21, "R47_optimizer": 19, "R48_optimizer": 15, "R49_optimizer": 17, "R50_optimizer": 15, "R51_optimizer": 7, "R52_optimizer": saved}}},
        "timings": parse_time(RUN / "H37.time"),
        "cross_line_diagnostics": {
            "F13_strictly_shorter_than_H37": fwins,
            "H37_strictly_shorter_than_F13": hwins,
            "ties": 1000 - fwins - hwins, "envelope_score": env,
            "note": "H37 ≤ H36 ≤ F13（R28 已取 min），所以 F13 无进一步融合空间；仅作诊断。"},
        "ledger": {"rows": "docs/reports/v17-r52/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(all_rows),
                   "note": "R51 H 链（1..33 阶段，33000 行）+ 本轮 stage_order=34 optimizer（1000 行）。"},
        "conclusion": (f"H36 132,510→132,493（−{saved}，{wins} 题）；"
                       f"H 累计 −3,967；F 仍 133,345。"
                       f"距 131,000：F 2,345，H 1,493。"),
        "next": "H 线 slack8 首轮 −17（14 题），优于 R50–R51 multibias 的 15/7；可继续 slack8 新 seed 或回 multibias。",
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True); f.write("\n")
    print(json.dumps({"accounting": summary["accounting"], "timings": summary["timings"],
                      "cross": summary["cross_line_diagnostics"], "validation": validation},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
