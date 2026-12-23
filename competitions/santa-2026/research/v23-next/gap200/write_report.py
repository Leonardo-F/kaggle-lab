#!/usr/bin/env python3
"""Render docs/reports/v23-next/gap200.md from summary.json (Chinese report)."""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "docs/reports/v23-next/gap200.md"
S = json.loads((HERE / "summary.json").read_text())
I, R, SC, M, V = S["inputs"], S["run"], S["score"], S["merge"], S["replay"]
L = S["ledger"]
by_id = {r["id"]: r for r in L}


def short(sha, n=12):
    return f"`{sha[:n]}…`" if len(sha) > n else f"`{sha}`"


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "| " + " | ".join(["---"] * len(headers)) + " |"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def parse_ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")


started, finished = parse_ts(R["started_at"]), parse_ts(R["finished_at"])
wall_min = R["wall_seconds"] / 60.0
cpu_total = R["cpu_seconds"]["total"]
improved = sorted((r for r in L if r["delta"] > 0), key=lambda r: (-r["delta"], r["id"]))
unchanged = [r for r in L if r["delta"] == 0]
worse = [r for r in L if r["delta"] < 0]
max_before, min_before = max(r["before"] for r in L), min(r["before"] for r in L)
max_after = max(r["after"] for r in L)
saved = SC["saved"]
pct = saved / SC["input"] * 100
shard_rows = []
for k in range(R["shards"]):
    n_k = R["shard_sizes"][k]
    rs = [r for r in L if r["shard"] == k]
    sl = R.get("shard_log", {}).get(f"{k:02d}", {})
    cpu_k = sl.get("cpu_seconds_binary", 0)
    wall_k = R.get("shard_active_wall_seconds", {}).get(f"{k:02d}", R["shard_wall_seconds"][f"{k:02d}"])
    shard_rows.append([f"{k:02d}", n_k, len(rs), sum(r["delta"] for r in rs), cpu_k, wall_k,
                       sl.get("wins", ""), sl.get("saved", "")])

if R.get("jobs_upgraded"):
    jobs_txt = (f"启动时 {R['jobs_start']} 并发（lead pass1 仍在跑）；{R['upgraded_at']} 检测到 lead pass1 "
                f"的 summary 后升到 {R['jobs_after']} 并发。")
else:
    jobs_txt = f"全程按 {R['jobs_start']} 并发（运行结束前 lead pass1 的 summary 未出现）。"

pause = S.get("pause")
pause_txt = ""
if pause:
    rr = str(pause.get("runner_resumed_at") or "")
    pause_txt = (
        "\n- **暂停记录**（`pause_state.json`）：" + pause["paused_at"][11:19] + " 由 lead 协调 SIGSTOP runner + 4 个在跑 shard，"
        + pause["shards_resumed_at"][11:19] + " 恢复 shard，"
        + (rr[11:19] + " 唤醒 runner" if rr else "随后唤醒 runner")
        + f"；shard 暂停 {pause['pause_seconds_shards']:.0f} s。当时外部 `proc_pid_rusage` 误报 v21 每进程只占 ~1% CPU，"
        + "后用进程自身 `time.process_time()`（10.68 s / 12.0 s wall = 89%）和 v21 `--time 20` 探针（20 CPU s / 22.1 s wall）"
        + "确认是测量假象；该暂停只增加 wall，不改变任何候选。完整记录见 `summary.json` 的 `pause`。\n"
    )

lead = ROOT / "experiments/v23-next/lead/pass1"
lead_note = "写报告时 `experiments/v23-next/lead/pass1/summary.json` 仍不存在。"
if (lead / "summary.json").exists():
    try:
        ls = json.loads((lead / "summary.json").read_text())
        lp = {r["id"]: json.loads(r["program"]) for r in csv.DictReader(open(lead / "out.csv", newline=""))}
        sub = sum(len(lp[r["id"]]) for r in L)
        lead_note = (f"写报告时 lead pass1 已完成（全千题 {ls.get('score')}，200 题子集 {sub}）；"
                     "它晚于本轮启动，未参与本轮的输入/合并/归属。")
    except Exception:
        lead_note = "写报告时 `experiments/v23-next/lead/pass1/` 有输出，但本轮未使用。"

if improved:
    imp_tbl = table(["id", "before", "after", "delta", "shard"],
                    [[r["id"], r["before"], r["after"], r["delta"], f"{r['shard']:02d}"] for r in improved])
else:
    imp_tbl = "（无：200 题均未严格变短）"

rep_in = V["input"]["python"]
rep_out = V["output"]["python"]
big_in = V["input"]["bigint"]
big_out = V["output"]["bigint"]

doc = f"""# v23 gap200：上一轮 gap-200 的 30 CPU s v21.6 pass

2026-12-24，`research/santa-roadmap`（worktree）。全部为本地步数（越低越好）；**没有提交
Kaggle，没有改 `src/`、main、默认版本或 `submissions/latest.json`，没有 commit/push**。

**结论**：200 题输入 **41,606 → 输出 41,584**，**省 22 步**，**17 / 200 题改善**；
输入与输出均通过 `src/verify.py` + BigInt `replay.cjs` 双回放 200/200 且逐字段一致。

## 0. 输入与口径

| 项 | 路径 | SHA-256 | 数量 | 分数 |
| --- | --- | --- | ---: | ---: |
| 官方题面 | `data/puzzles.csv` | {short(I['puzzles']['sha256'])} | {I['puzzles']['n']:,} | — |
| gap-200 列表 | `{I['ids']['path']}` | {short(I['ids']['sha256'])} | {I['ids']['n']} | — |
| 200 题子集题面 | `{I['subset_puzzles']['path']}` | {short(I['subset_puzzles']['sha256'])} | {I['subset_puzzles']['n']} | — |
| 输入候选（全千题） | `{I['input']['path']}` | {short(I['input']['sha256'])} | 1,000 | — |
| 200 题输入 | `research/v23-next/gap200/input.csv` | {short(rep_in['submission_sha256'])} | 200 | {SC['input']:,} |
| 200 题输出 | `research/v23-next/gap200/out.csv` | {short(rep_out['submission_sha256'])} | 200 | {SC['output']:,} |

- 200 个 ID 全部在 `data/puzzles.csv` 中（无重复、无缺失）。
- 输入选择：pass 启动（{started.strftime('%Y-%m-%d %H:%M:%S')}）时
  `experiments/v23-next/lead/pass1/summary.json` **不存在**（lead 的 10 s 千题 pass 仍在跑），
  因此按任务约定使用 131,503 研究候选，**未使用** lead pass1 输出。{lead_note}
  本轮没有把 lead pass1 的结果并入；200 题子集输出只含 183 个输入程序 + 17 个 v21 候选。
- 输入 200 题最长 {max_before}、最短 {min_before}；输出最长 {max_after}。

## 1. 结果

- **{SC['input']:,} → {SC['output']:,}**，**省 {saved} 步**（输入 −{saved}，{pct:.3f}%）；
  **improved {SC['improved']} / 200**（unchanged {SC['unchanged']}，worse {SC['worse']}）。
  改善题平均省 {sum(r['delta'] for r in improved) / max(1, len(improved)):.1f} 步/题。
- **运行**：`{R['binary']}`（SHA-256 {short(R['binary_sha256'])}），
  `--time {R['time_cpu_seconds_per_puzzle']:g} --seed {R['seed']} --threads 1 --cpu --multi-temp`；
  {R['shards']} shard × {R['shard_sizes'][0]} 题（输入列表 `i % {R['shards']}` 轮转）。{jobs_txt}
- **CPU/wall**：wall **{R['wall_seconds']:,} s**（{wall_min:.1f} min，含暂停），
  child CPU **{cpu_total:,} s**（user {R['cpu_seconds']['user']:,} / sys {R['cpu_seconds']['sys']:,}），
  折合 **{R['cpu_seconds_per_puzzle']} CPU s/题**（预算 30；二进制日志里的 `[ /30.0s ]` 合计
  {R.get('binary_clock_cpu_seconds', 0):,} s，基本用满预算）。扣掉 shard 暂停后有效 wall ≈
  **{R.get('active_wall_seconds', 0):,} s**（约 {R.get('active_wall_seconds', 0)/60:.1f} min），
  折合约 **{R.get('cpu_seconds_per_active_wall', 0)} 核**在算——同机 lead pass1 / variants 等多个 agent 的 v21
  并发，10 核机器上有效算力平均只有约 2 核，故 wall 远大于 CPU/并发。预算按 CPU 时间计，不按 wall 计。{pause_txt}
- 各 shard（25 题；`binary CPU s` 与 `log wins/saved` 来自该 shard 的 v21 日志，`effective wall s` 已扣暂停）：

{table(["shard", "题数", "accepted", "saved", "binary CPU s", "effective wall s", "log wins", "log saved"], shard_rows)}

- 改善题清单（`delta = before − after`，正 = 省步数）：

{imp_tbl}

- 逐题 ledger 共 200 行：`research/v23-next/gap200/ledger.csv` 与 `summary.json` 的 `ledger`
  （`id,before,after,delta,source,shard,candidate_len`）。`source` 为
  `v21.6:gap200-seed20261230-shard-XX` 表示采用该 shard 的 pass1 候选；否则为
  `input:baseline-131503`（保留输入）。`candidate_len` 是该题 v21 候选的长度（未接受时
  ≥ `before`）。

## 2. 合并规则与候选

- 8 个 shard 输出合计 {M['candidate_rows']} 行、{M['unique_ids']} 个唯一 ID，恰好覆盖 200 题
  （无缺失、无重复）。
- 每个候选先经 `algorithms.cone_graph.replay` 对完整题目回放；**非法 {len(M['invalid'])} 个**。
- 仅当 `len(candidate) < len(current)` 才替换（strictly shorter）；等长或更长一律保留输入。
  结果：accepted **{M['accepted']}**，not_shorter **{M['not_shorter']}**；与 v21 日志的
  17 wins / 22 saved 完全一致，另外 183 题的候选长度 ≥ before（`candidate_len` 可核对）。
- 合并后再对 200 题整体做一次 `cone_graph.replay` 与长度重算
  （`internal_cone_graph_replay={V['internal_cone_graph_replay']}`）。

## 3. 双回放（200 题子集）

| CSV | `src/verify.py` | `node research/joint-search/replay.cjs` | 一致 |
| --- | --- | --- | --- |
| `input.csv` | {rep_in['validated']}/{rep_in['puzzles']}，score {rep_in['score']:,}，max {rep_in['max_steps']}，sha {short(rep_in['submission_sha256'])} | {big_in['validated']}/{big_in['puzzles']}，score {big_in['score']:,}，max {big_in['max_steps']}，sha {short(big_in['submission_sha256'])} | {V['input_agree']} |
| `out.csv` | {rep_out['validated']}/{rep_out['puzzles']}，score {rep_out['score']:,}，max {rep_out['max_steps']}，sha {short(rep_out['submission_sha256'])} | {big_out['validated']}/{big_out['puzzles']}，score {big_out['score']:,}，max {big_out['max_steps']}，sha {short(big_out['submission_sha256'])} | {V['output_agree']} |

- 判据：`puzzles = validated = 200`；`score`、`max_steps`、`submission_sha256`、`puzzles_sha256`
  在两实现间逐字段相同，且等于本脚本按长度重算的分数。
- 回执：`research/v23-next/gap200/verify-input.python.json`、`verify-input.bigint.json`、
  `verify-output.python.json`、`verify-output.bigint.json`；子集题面 SHA-256
  {short(V['subset_puzzles_sha256'])}；BigInt `simulator_sha256` {short(big_out['simulator_sha256'])}。
- 范围：只对 **200 题子集**做了双回放，不是 1,000 题全量认证，也不是 Kaggle 榜分。

## 4. 来源、限制与复现

- 来源：输入是 `experiments/v22-roadmap/merged-v22-best-131503.csv`（131,503 研究候选）；
  所有新程序来自本仓库 `experiments/v21-tools/v21_triwalk_pro`（v21.6 研究二进制，非生产依赖），
  从该输入在 30 CPU s/题预算内独立搜索得到；没有使用他人提交或公开答案。
- 限制：
  - **单 seed 20261230、单次 pass**；v21.6 随机且按 CPU 到点截断，同参数重跑不保证逐字节相同。
  - 200 题来自上一轮 gap-200 列表（按 131,503 的 gap 选的难题），不是盲测 holdout，
    improved 比例不能外推到 1,000 题，也不能声称 holdout/unseen。
  - 30 CPU s 是每题上限；CPU 为 child 进程总时间（与二进制日志 `[ /30.0s ]` 合计 6,005.9 s 相符），
    逐题只有二进制日志的四舍五入值（每 shard 合计 750–753 s，基本用满预算）。
    wall 受同机其他 agent 并发与上述暂停影响，不代表独立机器性能。
  - 本轮是研究候选，不更新正式 best（`submissions/latest.json` 仍为 131,590）、
    `src/`、main 或默认版本；未 commit / 未 push。未运行 1,000 题全量验证和仓库测试。
- 复现（默认路径与参数都在 `run_gap200.py` 里）：

```bash
cd competitions/santa-2026
python3 research/v23-next/gap200/run_gap200.py            # 运行 + 合并 + 双回放 + 写 summary
python3 research/v23-next/gap200/postprocess.py           # 追加 pause 记录、shard 日志统计与有效 wall
python3 research/v23-next/gap200/write_report.py          # 由 summary.json 生成本页
```

  原始 shard 输出（`ids-XX.txt`、`log-XX.txt`、`out-XX.csv`）在 git-ignored 的
  `experiments/v23-next/gap200/pass1/`；`--skip-run` 可复用这些输出只重做合并与双回放。
"""
OUT.write_text(doc)
print(f"wrote {OUT} ({len(doc)} chars)")
