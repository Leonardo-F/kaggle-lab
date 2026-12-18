#!/usr/bin/env python3
"""V17 R11: v2-dev config screen, v2-check, full-F long-slack4 expansion.

Reads experiments/v17-r11-screen/ and experiments/v17-r11-full/F6.csv plus the
R09 F chain, builds docs/reports/v17-r11/{rows.csv,summary.json}.
Run from competitions/santa-2026: python research/v17/r11_screen.py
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

RUN = ROOT / "experiments/v17-r11-screen"
FULL = ROOT / "experiments/v17-r11-full"
OUT = ROOT / "docs/reports/v17-r11"
COHORT = ROOT / "experiments/roadmap-cohorts-v2"
R09_ROWS = ROOT / "docs/reports/v17-r09/rows.csv"
FBASE = ROOT / "submissions/joint-fresh-score-134336.csv"
HBASE = ROOT / "submissions/joint-hybrid-score-134039.csv"
BASE_ALIAS = "F5@submissions/joint-fresh-score-134336.csv"

DEV = [
    ("long", 604722, [2600, 17, 7, 5, 2, 9, 520]),
    ("long-slack4", 604722, [2600, 17, 7, 5, 4, 9, 520]),
    ("long-roots8", 604722, [2600, 17, 7, 8, 2, 9, 520]),
    ("long-polish14", 604722, [2600, 17, 7, 5, 2, 14, 520]),
    ("long-trials3600", 604722, [3600, 17, 7, 5, 2, 9, 720]),
    ("long-width20", 604722, [2600, 20, 7, 5, 2, 9, 520]),
    ("long-restart260", 604722, [2600, 17, 7, 5, 2, 9, 260]),
]
CHOSEN = ("long-slack4", 604722, [2600, 17, 7, 5, 4, 9, 520])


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
    dev_ids = (COHORT / "v2-dev.ids").read_text().split()
    check_ids = (COHORT / "v2-check.ids").read_text().split()
    assert len(dev_ids) == len(set(dev_ids)) == 24
    assert len(check_ids) == len(set(check_ids)) == 24
    assert not (set(dev_ids) & set(check_ids))
    all_ids = list(official)

    fbase = read_programs(FBASE)
    hbase = read_programs(HBASE)
    r09 = read_rows(R09_ROWS)
    fstate = {r["id"]: r for r in r09 if r["route"] == "F" and r["stage_order"] == "2"}
    assert set(fstate) == set(all_ids)
    for pid in all_ids:
        assert int(fstate[pid]["after_steps"]) == len(fbase[pid])
        assert fstate[pid]["program_sha256"] == digest(fbase[pid])

    # All candidate outputs whose paths we need.
    files: dict[tuple[str, str], Path] = {}
    for arm, _, _ in DEV:
        files[("dev", arm)] = RUN / f"{arm}.csv"
    files[("check", CHOSEN[0])] = RUN / f"check-{CHOSEN[0]}.csv"
    files[("full1000", CHOSEN[0])] = FULL / "F6.csv"
    programs = {k: read_programs(p) for k, p in files.items()}
    for k, v in programs.items():
        assert list(v) == all_ids, k

    rows = []
    summaries: dict[str, dict] = {"dev": {}, "check": {}, "full1000": {}}
    validation = {}

    def emit(split: str, arm: str, seed: int, params: list[int], ids: list[str],
             file_key: str, out_path: Path, stage_token: str) -> dict:
        prog = programs[file_key]
        stats = _stats(prog, ids)
        summaries[split][arm] = dict(
            **stats, seed=seed, params=params,
            time=read_time(out_path.with_suffix(".time")),
            csv_sha256=sha(out_path),
        )
        for pid in ids:
            b = fstate[pid]
            bsteps = int(b["after_steps"])
            bsha = b["program_sha256"]
            blineage = parse_lineage(b["lineage"])
            assert bsteps == len(fbase[pid]) and bsha == digest(fbase[pid])
            p = prog[pid]
            asteps, asha = len(p), digest(p)
            assert asteps <= bsteps
            improved = asteps < bsteps
            if improved:
                nl = blineage + [(stage_token, asteps)]
                status = "selected"
                reason = f"{stage_token} 严格缩短 {bsteps - asteps} 步"
                csteps, csha = asteps, asha
            else:
                assert asha == bsha
                nl = blineage
                status = "unobservable"
                reason = "未严格缩短；run.py 只保留胜者，落选候选不可观察"
                csteps, csha = "", ""
            rows.append(dict(
                run_id="v17-r11", split=split, route="F", arm=arm, id=pid,
                stratum=strata[pid], stage_order=1, stage_id="base", kind="base",
                input_refs=f"{BASE_ALIAS}:{bsha}", seed="",
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps="", candidate_program_sha256="",
                after_steps=bsteps, program_sha256=bsha, net_saved=0, selected=0,
                root=blineage[0][0], source=b["source"], last=blineage[-1][0],
                lineage=fmt(blineage), cpu_seconds="", status="base",
                reason="本轮起点（F5 / R09 末态）",
            ))
            rows.append(dict(
                run_id="v17-r11", split=split, route="F", arm=arm, id=pid,
                stratum=strata[pid], stage_order=2, stage_id=stage_token, kind="optimizer",
                input_refs=(f"{BASE_ALIAS}:{bsha}|{stage_token}@"
                            f"{out_path.relative_to(ROOT)}:{asha if improved else 'unobservable'}"),
                seed=child_seed(seed, pid),
                before_steps=bsteps, before_program_sha256=bsha,
                candidate_steps=csteps, candidate_program_sha256=csha,
                after_steps=asteps, program_sha256=asha,
                net_saved=bsteps - asteps, selected=int(improved),
                root=nl[0][0], source=(stage_token if improved else b["source"]),
                last=nl[-1][0], lineage=fmt(nl), cpu_seconds="",
                status=status, reason=reason,
            ))
        return summaries[split][arm]

    def _stats(prog: dict[str, list], ids: list[str]) -> dict:
        saved = 0
        wins = ties = losses = 0
        bs = Counter()
        bw = Counter()
        total = 0
        for pid in ids:
            before = len(fbase[pid])
            after = len(prog[pid])
            total += after
            d = before - after
            assert d >= 0
            saved += d
            if d > 0:
                wins += 1
                bs[strata[pid]] += d
                bw[strata[pid]] += 1
            elif d == 0:
                ties += 1
            else:
                losses += 1
        return dict(saved=saved, wins=wins, ties=ties, losses=losses,
                    total_steps=total,
                    by_stratum_saved={g: bs[g] for g in ("independent", "bands", "compact")},
                    by_stratum_wins={g: bw[g] for g in ("independent", "bands", "compact")})

    for arm, seed, params in DEV:
        emit("dev", arm, seed, params, dev_ids, ("dev", arm), RUN / f"{arm}.csv", arm)
    arm, seed, params = CHOSEN
    emit("check", arm, seed, params, check_ids, ("check", arm),
         RUN / f"check-{arm}.csv", arm)
    emit("full1000", arm, seed, params, all_ids, ("full1000", arm), FULL / "F6.csv", arm)

    # Invariants.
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
        assert rs[1]["program_sha256"] == digest(programs[(key[0], key[1])][key[2]])
    for split in ("dev", "check", "full1000"):
        for arm, st in summaries[split].items():
            assert sum(int(r["net_saved"]) for r in rows
                       if r["split"] == split and r["arm"] == arm) == st["saved"]

    # Dual replay validation for all 9 outputs.
    for split, arm in files:
        stem = "check-long-slack4" if split == "check" else (
            "F6" if split == "full1000" else arm)
        base_dir = FULL if split == "full1000" else RUN
        py = json.loads((base_dir / f"{stem}.python.json").read_text())
        bi = json.loads((base_dir / f"{stem}.bigint.json").read_text())
        assert py["validated"] == 1000 and bi["validated"] == 1000, (split, arm)
        assert all(bi[k] == v for k, v in py.items()), (split, arm)
        assert py["submission_sha256"] == sha(files[(split, arm)]), (split, arm)
        validation[f"{split}/{arm}"] = {
            "score": py["score"], "max_steps": py["max_steps"],
            "csv_sha256": py["submission_sha256"], "validated": 1000,
        }
    assert len(validation) == 9

    # Gates: dev winner by saved; check and full thresholds (>=3 saved, >=2 wins).
    dev_winner = max(summaries["dev"], key=lambda a: (summaries["dev"][a]["saved"],
                                                      summaries["dev"][a]["wins"]))
    assert dev_winner == CHOSEN[0]
    dev = summaries["dev"][dev_winner]
    chk = summaries["check"][dev_winner]
    gate = {
        "dev_winner": dev_winner,
        "dev_pass": dev["saved"] >= 3 and dev["wins"] >= 2,
        "check_pass": chk["saved"] >= 3 and chk["wins"] >= 2,
    }
    gate["both_pass"] = gate["dev_pass"] and gate["check_pass"]

    # Full-F results and cumulative accounting.
    full = summaries["full1000"][dev_winner]
    fscore = full["total_steps"]
    assert fscore == 134336 - full["saved"]
    hscore = sum(len(v) for v in hbase.values())
    # Cross-line diagnostics vs untouched H6.
    fwins = [k for k in all_ids if len(programs[("full1000", dev_winner)][k]) < len(hbase[k])]
    hwins = [k for k in all_ids if len(hbase[k]) < len(programs[("full1000", dev_winner)][k])]
    envelope = sum(min(len(programs[("full1000", dev_winner)][k]), len(hbase[k])) for k in all_ids)

    summary = {
        "round": "V17 R11",
        "title": "新 v2-dev/check 配置筛选（F 线）+ long-slack4 千题扩样：F 134,336→F6",
        "context": {
            "F_base": {"path": "submissions/joint-fresh-score-134336.csv",
                       "sha256": sha(FBASE), "score": 134336},
            "H_untouched": {"path": "submissions/joint-hybrid-score-134039.csv",
                            "sha256": sha(HBASE), "score": hscore},
            "cohorts": {
                "dev": {"file": "experiments/roadmap-cohorts-v2/v2-dev.ids",
                        "sha256": sha(COHORT / "v2-dev.ids"), "n": 24},
                "check": {"file": "experiments/roadmap-cohorts-v2/v2-check.ids",
                          "sha256": sha(COHORT / "v2-check.ids"), "n": 24},
                "note": "v2-dev/v2-check 用新 hash 前缀 santa131-v2 生成，但审计报告 REPORT5 发现"
                        "与 E1–E3 重叠 12 题（dev 4：0235/0419/0629/0786；check 8：0062/0151/0232/0317/"
                        "0413/0415/0531/0799），并非全新互斥题组。R11 千题 F6 覆盖全 1000 题，结果不受影响；"
                        "dev/check 筛选 gate 仅作部分参考。后续真正互斥筛选见 cohorts_v3.py / R14。",
            },
        },
        "dev": summaries["dev"],
        "check": summaries["check"],
        "full1000": summaries["full1000"],
        "gate": gate,
        "validation": validation,
        "accounting": {
            "F": {"base": 134336, "after": fscore,
                  "saved": full["saved"], "wins": full["wins"],
                  "gap_to_131000": fscore - 131000,
                  "total_from_F0": 137137 - fscore,
                  "breakdown": {"R04": 1807, "R06": 495, "R09": 499,
                                "R11": full["saved"]}},
            "H": {"current": hscore, "gap_to_131000": hscore - 131000,
                  "total_from_H0": 136460 - hscore,
                  "note": "本轮未动 H；R12 可将新 F6 逐题融入。"},
        },
        "cross_line_diagnostics": {
            "F_strictly_shorter": len(fwins), "H_strictly_shorter": len(hwins),
            "ties": 1000 - len(fwins) - len(hwins), "envelope_score": envelope,
            "note": "仅诊断；R12 可做 F6→H 逐题融合。",
        },
        "ledger": {"rows": "docs/reports/v17-r11/rows.csv",
                   "rows_sha256": None, "rows_count": len(rows),
                   "note": "仅 F 线：v2-dev 7 臂 ×24、v2-check long-slack4 ×24、"
                           "full1000 long-slack4 ×1000；base 行=F5（R09 末态）。"},
        "decision": "proceed" if gate["both_pass"] else "stop",
    }

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with (OUT / "rows.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    summary["ledger"]["rows_sha256"] = sha(OUT / "rows.csv")

    summary["conclusion"] = (
        f"v2-dev 7 配置中 long-slack4 最高：saved {dev['saved']} / wins {dev['wins']}；"
        f"v2-check saved {chk['saved']} / wins {chk['wins']} → 两批通过。"
        f"千题 F：134,336→{fscore}（−{full['saved']}，{full['wins']} 题）。"
        f"距 131,000：F {fscore - 131000}，H {hscore - 131000}。"
    )
    summary["next"] = (
        f"R12：把 F6 逐题融合进 H6（当前 F 短于 H {len(fwins)} 题，envelope {envelope}）；"
        "然后视情况继续 F 上的新配置/新种子筛选或转向原始分数。"
    )
    with (OUT / "summary.json").open("w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    print(json.dumps({"gate": gate,
                      "dev": {a: (summaries["dev"][a]["saved"], summaries["dev"][a]["wins"])
                              for a in summaries["dev"]},
                      "check": (chk["saved"], chk["wins"]),
                      "full1000": (full["saved"], full["wins"], fscore),
                      "cross": summary["cross_line_diagnostics"],
                      "rows": len(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
