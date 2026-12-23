# v23 gap200 — 上一轮 gap-200 的 30 CPU s v21.6 pass

2026-12-24，`research/santa-roadmap`。研究记录：不改 `src/`、main、默认版本或
`submissions/latest.json`，不 commit/push。

## 输入

- 官方题面 `data/puzzles.csv`（SHA-256 `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`）。
- 做题列表 `experiments/v18-src/v17f/top200-gap-ids.txt`（200 个 ID，SHA-256
  `b348f6a74c733bb488871e4ff142739a689583698473ba6d0886f6dd7dfff3a2`）；切出
  `puzzles-gap200.csv`（200 题子集题面）。
- 输入候选 `experiments/v22-roadmap/merged-v22-best-131503.csv`（SHA-256
  `4f26d15472938ba191d9becbc1358301de21dcf990c0e70e4dd0ae9c918e7a0a`），200 题子集
  `input.csv`，输入分 41,606。
  - 若 `experiments/v23-next/lead/pass1/summary.json` 在 pass 启动时已存在，脚本会用
    `experiments/v23-next/lead/pass1/out.csv` 作为输入（本次启动时不存在，见 `summary.json`
    的 `inputs`）。
- 运行工具 `experiments/v21-tools/v21_triwalk_pro`（SHA-256
  `46c0cb147670064f62f0c7601d37cb3aa34d12fbcc54f2517e6922c558828aa1`），
  `DYLD_LIBRARY_PATH=LD_LIBRARY_PATH=experiments/v21-tools`，`OMP_NUM_THREADS=1`。

## 运行

```bash
cd competitions/santa-2026
python3 research/v23-next/gap200/run_gap200.py
```

默认参数：`--time 30 --seed 20261230 --shards 8 --jobs 4 --jobs-after 8`；每个 shard 25 题
（输入列表 `i % 8` 轮转），每题 `--cpu --multi-temp --threads 1`。启动时先用 4 个 shard
并发，检测到 `experiments/v23-next/lead/pass1/summary.json` 后自动升到 8 并发。`--skip-run`
可复用 `experiments/v23-next/gap200/pass1/out-XX.csv` 只重做合并与双回放。

## 产物

| 文件 | 内容 |
| --- | --- |
| `out.csv` | 合并后 200 题输出（`id,program`） |
| `summary.json` | 输入/输出分、saved、improved、CPU/wall、逐题 ledger、双回放 receipts |
| `ledger.csv` / `ledger.json` | 逐题 `id,before,after,delta,source,shard,candidate_len` |
| `puzzles-gap200.csv` / `input.csv` | 200 题子集题面与输入 CSV |
| `verify-input.*.json`, `verify-output.*.json` | `src/verify.py` 与 `node research/joint-search/replay.cjs` 回执 |
| `run_gap200.py` / `write_report.py` | 运行脚本 / 报告生成脚本 |
| `experiments/v23-next/gap200/pass1/` | 8 个 shard 的 `ids-XX.txt`、`log-XX.txt`、`out-XX.csv`（git-ignored） |
| `docs/reports/v23-next/gap200.md` | 中文报告 |

## 合并规则

- 每个 shard 输出必须恰好覆盖本 shard 的 25 个 ID（200 行、无缺失/重复）。
- 候选先经 `algorithms.cone_graph.replay` 对完整题目回放；非法候选不接收（0 个）。
- 仅当 `len(candidate) < len(current)` 才替换；等长或更长保留输入（strictly shorter）。
- `delta = before - after`（正数 = 省步数）；`source` 为
  `v21.6:gap200-seed20261230-shard-XX`（采用该 shard 的 pass1 候选）或
  `input:baseline-131503`（保留输入）。
- 输入和输出都用 `src/verify.py` 与 `node research/joint-search/replay.cjs` 对 200 题
  子集各做一次回放，`puzzles=validated=200` 且两份结果逐字段一致。
