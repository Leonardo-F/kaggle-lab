# v49 v21 10 s + 刷新 variants：131,157 → 131,155（−2，2 题）

2026-12-25。同一刷新 variants 池（6,979 条 / 990 题）再跑一轮 v21.6 10 s
（seed 20261259）；未改 main/latest/默认，未推送。

- 输入 `experiments/v48-v21-variants/out.csv`（131,157，SHA `07ccc6fd…7e68`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v48-v21-variants/out.csv --outdir experiments/v49-v21-variants --time 10 --seed 20261259 --jobs 10 --variants-jsonl experiments/v48-variants/variants.jsonl`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,051.9 s，
  shell time user 164m0s + sys 2m53s（约 10,013 CPU s）。
- 结果 **131,155**，仅 2 题各 1 步（`scored_0649 117→116`、`scored_0275 139→138`），
  合计 **−2 步**；最长 290；`src/verify.py` 与 BigInt 1,000/1,000，
  submission SHA-256 `9cdd97c6…cd53`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 候选 CSV 已入库 `submissions/joint-best-per-puzzle-score-131155.csv`（SHA-256
  `9cdd97c6…cd53`）；`submissions/latest.json` 仍指向 131,590 正式归档，未变。

**判断**：v48 刷新 variants 的一轮只省 7 步，v49 同一池新 seed 只省 2 步，
常规 v21 的边际已基本耗尽；结构假设（v29 两新值、v30 union-topK、top-12/24
高频子集）也连续无胜或超时。继续加 seed 的预期收益 <2 步/轮（约 17 分钟 wall），
不建议再批量烧算力。当前 **131,155**，距 131,000 还有 155 步（严格低于需再省 156 步）。
