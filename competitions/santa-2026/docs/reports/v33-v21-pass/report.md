# v33 v21 10 s 固定种子 pass：131,324 → 131,303（−21，17 题）

2026-12-25。接 v32 的 131,324 候选，再跑一轮同配置 v21.6 10 s pass
（seed 20261243）；未改 main/latest/默认，未推送。

- 输入 `experiments/v32-v21-pass/out.csv`（131,324，SHA `6aac8bc4…94fa0`）。
- 命令：`python3 research/v23-next/lead/v21_pass.py --input experiments/v32-v21-pass/out.csv --outdir experiments/v33-v21-pass --time 10 --seed 20261243 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,172.1 s，
  shell time user 163m25s + sys 3m36s（约 10,021 CPU s）。
- 结果 **131,303**，17 题严格改善，合计 **−21 步**，最多 3 步（`scored_0350 55→52`），
  最长 290；`src/verify.py` 与 BigInt 均 1,000/1,000，
  submission SHA-256 `1f5f7d28…cc53`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 相对 <131,000 还差 **303** 步。
