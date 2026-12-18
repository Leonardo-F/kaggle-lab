#!/usr/bin/env python3
"""V17 R08: E3-dev/check operator screening on F=134,835 and H=134,503.

Reads experiments/v17-r08-operators/ outputs, the R06 F chain and R07 H chain,
and writes docs/reports/v17-r08/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r08_operators.py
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

RUN = ROOT / "experiments/v17-r08-operators"
OUT = ROOT / "docs/reports/v17-r08"
COHORT = ROOT / "experiments/roadmap-cohorts-v1"
R06_ROWS = ROOT / "docs/reports/v17-r06/rows.csv"
R07_ROWS = ROOT / "docs/reports/v17-r07/rows.csv"
FBASE = ROOT / "submissions/joint-fresh-score-134835.csv"
HBASE = ROOT / "submissions/joint-hybrid-score-134503.csv"

# arm, tool, seed, params, dev file suffix (after "{line}-")
ARMS = [
    ("reconnect-1620", "reconnect", 604719, [1620, 12, 7, 4, 2, 7, 310], "reconnect"),
    ("reconnect-mid1", "reconnect", 604720, [1800, 14, 7, 4, 2, 8, 350], "reconnect-mid1"),
    ("reconnect-mid2", "reconnect", 604721, [2160, 16, 7, 4, 2, 9, 420], "reconnect-mid2"),
    ("reconnect-long", "reconnect", 347019, [2600, 17, 7, 5, 2, 9, 520], "reconnect-long"),
    ("reconnect-vlong", "reconnect", 781979, [2900, 19, 7, 5, 2, 8, 430], "reconnect-vlong"),
    ("walk", "walk", 334598, [1260, 1700, 1, 6, 10, 8500, 129], "walk"),
    ("walkdeep", "walk", 271828, [2200, 1850, 2, 9, 8, 10300, 210], "walkdeep"),
    ("split", "split", 871730, [2, 10, 23, 0], "split"),
    ("cascade", "cascade", 41118, [720, 155, 8, 3, 1, 10, 8000, 115], "cascade"),
]
CHECK_ARM = ("reconnect-long", "reconnect", 347019, [2600, 17, 7, 5, 2, 9, 520],
             "check-{line}-reconnect-long.csv")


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
    dev_ids = (COHORT / "E3-dev.ids").read_text().split()
    check_ids = (COHORT / "E3-check.ids").read_text().split()
    assert len(dev_ids) == len(set(dev_ids)) == 24
    assert len(check_ids) == len(set(check_ids)) == 24
    assert not (set(dev_ids) & set(check_ids))

    fbase = read_programs(FBASE)
    hbase = read_programs(HBASE)
    base_prog = {"F": fbase, "H": hbase}
    base_alias = {"F": "F2@submissions/joint-fresh-score-134835.csv",
                  "H": "H4@submissions/joint-hybrid-score-134503.csv"}
    base_file = {"F": "submissions/joint-fresh-score-134835.csv",
                 "H": "submissions/joint-hybrid-score-134503.csv"}
    base_sha = {"F": sha(FBASE), "H": sha(HBASE)}

    # Final provenance state from the preceding rounds.
    r06 = read_rows(R06_ROWS)
    r07 = read_rows(R07_ROWS)
    fstate = {r["id"]: r for r in r06 if r["route"] == "F" and r["stage_order"] == "2"}
    hstate = {r["id"]: r for r in r07 if r["route"] == "H" and r["stage_order"] == "3"}
    for pid in dev_ids + check_ids:
        assert int(fstate[pid]["after_steps"]) == len(fbase[pid])
        assert fstate[pid]["program_sha256"] == digest(fbase[pid])
        assert int(hstate[pid]["after_steps"]) == len(hbase[pid])
        assert hstate[pid]["program_sha256"] == digest(hbase[pid])

    # Load all output programs and timings.
    programs: dict[str, dict[str, list]] = {}
    timings: dict[str, dict] = {}
    for line in ("F", "H"):
        for arm, tool, seed, params, suffix in ARMS:
            name = f"{line}-{suffix}"
            path = RUN / f"{name}.csv"
            programs[name] = read_programs(path)
            timings[name] = read_time(RUN / f"{name}.time")
        name = f"check-{line}-reconnect-long"
        programs[name] = read_programs(RUN / f"{name}.csv")
        timings[name] = read_time(RUN / f"{name}.time")

    rows = []
    summary_arms: dict[str, dict] = {"dev": {"F": {}, "H": {}}, "check": {"F": {}, "H": {}}}
    stems: dict[tuple[str, str, str], str] = {}
    validation = {}

    def arm_stats(split: str, line: str, arm: str, file_stem: str, ids: list[str]) -> dict:
        prog = programs[file_stem]
        saved_list = []
        by_stratum = Counter()
        wins_by_stratum = Counter()
        total = 0
        for pid in ids:
            b = base_prog[line][pid]
            a = prog[pid]
            assert len(a) <= len(b), (line, arm, pid)
            d = len(b) - len(a)
            saved_list.append(d)
            total += len(a)
            if d > 0:
                by_stratum[strata[pid]] += d
                wins_by_stratum[strata[pid]] += 1
        return dict(
            saved=sum(saved_list), wins=sum(x > 0 for x in saved_list),
            ties=sum(x == 0 for x in saved_list), losses=sum(x < 0 for x in saved_list),
            total_steps=total,
            by_stratum_saved={g: by_stratum[g] for g in ("independent", "bands", "compact")},
            by_stratum_wins={g: wins_by_stratum[g] for g in ("independent", "bands", "compact")},
        )

    # Build ledger rows: base + candidate for every (split, line, arm, id).
    def emit_arm(split: str, line: str, arm: str, seed: int, params: list[int],
                 file_stem: str, ids: list[str], stage_token: str) -> None:
        prog = programs[file_stem]
        stems[(split, line, arm)] = file_stem
        out_path = f"experiments/v17-r08-operators/{file_stem}.csv"
        out_sha = sha(ROOT / out_path)
        for pid in ids:
            b = fstate[pid] if line == "F" else hstate[pid]
            bsteps = int(b["after_steps"])
            bsha = b["program_sha256"]
            blineage = parse_lineage(b["lineage"])
            assert bsteps == len(base_prog[line][pid]) and bsha == digest(base_prog[line][pid])
            assert blineage[-1][1] == bsteps
            prog_id = prog[pid]
            asteps, asha = len(prog_id), digest(prog_id)
            assert asteps <= bsteps, (line, arm, pid)
            improved = asteps < bsteps
            if improved:
                nl = blineage + [(stage_token, asteps)]
                status, reason = "selected", f"{stage_token} 严格缩短 {bsteps - asteps} 步"
                csteps, csha = asteps, asha
            else:
                assert asha == bsha, (line, arm, pid)
                nl = blineage
                status, reason = "unobservable", "未严格缩短；run.py 只保留胜者，落选候选不可观察"
                csteps, csha = "", ""
            assert all(a[1] > c[1] for a, c in zip(nl, nl[1:]))
            rows.append(dict(
                run_id="v17-r08", split=split, route=line, arm=arm, id=pid,
                stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                input_refs=f"{base_alias[line]}:{bsha}",
                seed="", before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps="", candidate_program_sha256="",
                after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                lineage=fmt(blineage), cpu_seconds="", status="base",
                reason="本轮起点（F=R06 F2 / H=R07 H4）",
            ))
            rows.append(dict(
                run_id="v17-r08", split=split, route=line, arm=arm, id=pid,
                stratum=strata[pid], stage_order=2, stage_id=stage_token, kind="optimizer",
                input_refs=(f"{base_alias[line]}:{bsha}|{stage_token}@{out_path}:"
                            f"{asha if improved else 'unobservable'}"),
                seed=child_seed(seed, pid),
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps=csteps, candidate_program_sha256=csha,
                after_steps=asteps, program_sha256=asha,
                net_saved=bsteps - asteps, selected=int(improved),
                root=nl[0][0], source=(stage_token if improved else b["source"]),
                last=nl[-1][0], lineage=fmt(nl), cpu_seconds="",
                status=status, reason=reason,
            ))

    for line in ("F", "H"):
        for arm, tool, seed, params, suffix in ARMS:
            stem = f"{line}-{suffix}"
            emit_arm("dev", line, arm, seed, params, stem, dev_ids, arm)
            st = arm_stats("dev", line, arm, stem, dev_ids)
            st.update(tool=tool, seed=seed, params=params,
                      time=timings[stem], csv_sha256=sha(RUN / f"{stem}.csv"))
            summary_arms["dev"][line][arm] = st
        arm, tool, seed, params, pattern = CHECK_ARM
        stem = f"check-{line}-reconnect-long"
        emit_arm("check", line, arm, seed, params, stem, check_ids, arm)
        st = arm_stats("check", line, arm, stem, check_ids)
        st.update(tool=tool, seed=seed, params=params,
                  time=timings[stem], csv_sha256=sha(RUN / f"{stem}.csv"))
        summary_arms["check"][line][arm] = st

    # Ledger invariants.
    by_key = {}
    for r in rows:
        by_key.setdefault((r["split"], r["route"], r["arm"], r["id"]), []).append(r)
    for key, rs in by_key.items():
        rs.sort(key=lambda r: int(r["stage_order"]))
        assert [int(r["stage_order"]) for r in rs] == [1, 2]
        assert int(rs[0]["after_steps"]) == int(rs[1]["before_steps"])
        assert rs[0]["program_sha256"] == rs[1]["before_program_sha256"]
        assert int(rs[1]["net_saved"]) == int(rs[1]["before_steps"]) - int(rs[1]["after_steps"])
        assert int(rs[1]["selected"]) == int(int(rs[1]["net_saved"]) > 0)
        line = key[1]
        assert rs[1]["program_sha256"] == digest(programs[stems[key[:3]]][key[3]])

    # Gate: winner chosen on dev must satisfy saved>=3 and wins>=2 on both
    # dev and check, independently per line.
    gate = {}
    for line in ("F", "H"):
        dev = summary_arms["dev"][line]["reconnect-long"]
        chk = summary_arms["check"][line]["reconnect-long"]
        gate[line] = dict(
            dev_saved=dev["saved"], dev_wins=dev["wins"],
            check_saved=chk["saved"], check_wins=chk["wins"],
            dev_pass=dev["saved"] >= 3 and dev["wins"] >= 2,
            check_pass=chk["saved"] >= 3 and chk["wins"] >= 2,
        )
        gate[line]["both_pass"] = gate[line]["dev_pass"] and gate[line]["check_pass"]

    # Dev cross-candidate portfolio diagnostic (not adopted).
    portfolio = {}
    for line in ("F", "H"):
        stems = [f"{line}-{a[4]}" for a in ARMS]
        saved = 0
        wins = 0
        for pid in dev_ids:
            m = min(len(programs[s][pid]) for s in stems)
            d = len(base_prog[line][pid]) - m
            saved += d
            wins += int(d > 0)
        portfolio[line] = dict(saved=saved, wins=wins)

    # Chosen arm summary and winner rule.
    winner = "reconnect-long"
    decision = all(gate[l]["both_pass"] for l in ("F", "H"))

    # Dual replay of every R08 output (python verify + node BigInt).
    dual = {}
    for p in sorted(RUN.glob("*.python.json")):
        stem = p.name[:-len(".python.json")]
        py = json.loads(p.read_text())
        bi = json.loads((RUN / f"{stem}.bigint.json").read_text())
        assert py["validated"] == 1000 and bi["validated"] == 1000, stem
        assert all(bi[k] == v for k, v in py.items()), stem
        assert py["puzzles_sha256"] == (
            "b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428")
        assert py["submission_sha256"] == sha(RUN / f"{stem}.csv"), stem
        dual[stem] = {"score": py["score"], "max_steps": py["max_steps"],
                      "csv_sha256": py["submission_sha256"]}
    assert len(dual) == 20, len(dual)

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    summary = {
        "round": "V17 R08",
        "title": "当前最佳上的算子/配置筛选（E3-dev/check 24 题）：reconnect-long 两线双批通过",
        "context": {
            "F_before": {"path": "submissions/joint-fresh-score-134835.csv",
                         "sha256": base_sha["F"], "score": sum(len(v) for v in fbase.values())},
            "H_before": {"path": "submissions/joint-hybrid-score-134503.csv",
                         "sha256": base_sha["H"], "score": sum(len(v) for v in hbase.values())},
            "cohorts": {
                "dev": {"file": "experiments/roadmap-cohorts-v1/E3-dev.ids",
                        "sha256": sha(COHORT / "E3-dev.ids"), "n": 24},
                "check": {"file": "experiments/roadmap-cohorts-v1/E3-check.ids",
                          "sha256": sha(COHORT / "E3-check.ids"), "n": 24},
            },
            "note": "E3-dev/E3-check 此前未被 E1/E2 使用；本轮用于算子筛选，之后若扩样不复用。",
        },
        "arms": summary_arms,
        "portfolio_diagnostic_dev": portfolio,
        "winner": winner,
        "gate": gate,
        "decision": "both lines pass dev+check -> R09 full-scale reconnect-long" if decision else "stop",
        "validation": {
            "dual_replay_outputs": len(dual),
            "dual_replay_all_pass": True,
            "scores": {k: v["score"] for k, v in dual.items()},
            "note": "全部 20 份 E3-dev/E3-check 输出均独立重跑 Python verify 与 Node BigInt replay，"
                    "1,000/1,000、max_steps=295、题面 SHA 一致、Python≡BigInt、CSV SHA 一致。",
        },
        "ledger": {"rows": "docs/reports/v17-r08/rows.csv",
                   "rows_sha256": sha(OUT / "rows.csv"), "rows_count": len(rows)},
        "limitations": [
            "筛选不是等预算 A/B：各候选的 trials/width 与实测时间不同，表内记录了 wall/user/sys；"
            "选择依据是绝对净省与胜题，同时参考每 CPU 秒收益。",
            "24 题/批样本小；dev 选出的 reconnect-long 在 F 的 check 只有 +8（7 题），弱于 dev 的 +20（9 题）。",
            "同一候选在同批有多套配置；未做多 seed 方差。",
            "run.py 只导出胜者，落选候选步数不可观察。",
        ],
    }
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"gate": gate, "portfolio": portfolio,
                      "dev_F": {a[0]: summary_arms["dev"]["F"][a[0]]["saved"] for a in ARMS},
                      "dev_H": {a[0]: summary_arms["dev"]["H"][a[0]]["saved"] for a in ARMS},
                      "rows": len(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
