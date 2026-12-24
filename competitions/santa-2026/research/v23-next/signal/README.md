# v23 signal：预注册复现（compile-length 从零选择 × v21.6 3 CPU s）

结论：**NOT CONFIRMED**。报告见
[`../../../docs/reports/v23-next/signal.md`](../../../docs/reports/v23-next/signal.md)。

一句话：在全新 100 题上，接同一 v21.6 3 CPU s 后 `Σ(A_after−B_after)=+11`（G1 ✓）、
B 严格胜 24 题（G2 ✓），但去掉唯一最大胜题（`scored_0893`，+9）后只剩 +2（G3 ✗），
且 B 有一题 `scored_0104` 的日志 CPU 8.3 s 超过预注册的 6.0 s 单题上限（G5 ✗）。
裸分（次要）`Σ(A_zero−B_zero)=+5`（B 胜/负/平 10/8/82）。

## 文件

| 文件 | 内容 |
|---|---|
| `cohort.json`, `subset_puzzles.csv`, `subset_ids.txt` | 冻结的新 100 题 cohort（24 independent / 21 bands / 55 compact） |
| `freeze.json`, `freeze.sha256` | 预注册设计、门槛、输入/代码/二进制哈希；`freeze.json` sha256 `48e199d6…e53e` |
| `build_cohort.py`, `freeze_prereg.py` | cohort / freeze 的生成脚本（已冻结，重跑会改变时间戳与哈希） |
| `run_b.py` | 跑 B-from-zero（`v22 fromzero/chain.py::search_v19_compilechoice`，可恢复） |
| `run_after.py` | 两臂各跑 v21.6 3 CPU s（`--cpu --multi-temp --threads 1 --seed 20261232`，8 shard） |
| `validate.py` | 4 条 CSV 的 `src/verify.py` + `research/joint-search/replay.cjs` 双回放 |
| `analyze.py` | 逐题 ledger、summary 与预注册 gate（见 `post_freeze_notes.json` 的一行断言修复记录） |
| `ledger.csv`, `summary.json`, `gate.json`, `validation.json`, `receipts/` | 结果与回执 |
| `post_freeze_notes.json` | 运行偏差与 freeze 后分析脚本修正的透明记录 |

原始 CSV、B-zero 逐题输出、v21 shard log 在 `experiments/v23-next/signal/`（git-ignored）。

## 复现

```sh
cd competitions/santa-2026
# 注意：build_cohort/freeze_prereg 会写时间戳，重跑哈希会变；复现请直接使用冻结文件。
python3 research/v23-next/signal/build_cohort.py
python3 research/v23-next/signal/freeze_prereg.py
python3 research/v23-next/signal/run_b.py --jobs 8 \
  --out experiments/v23-next/signal/B-zero.json --csv experiments/v23-next/signal/B-zero.csv
python3 research/v23-next/signal/run_after.py --jobs 8
python3 research/v23-next/signal/validate.py
python3 research/v23-next/signal/analyze.py
```

实际执行中 B-zero 在 20/100 后被 lead 要求暂停（机器 loadavg ~268），随后用 4 worker
从 `B-zero.json.partial.jsonl` 续跑完成；worker 数只影响墙钟，不影响逐题结果。详见
`post_freeze_notes.json` 的 D1。
