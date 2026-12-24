# v32 v21 10 s 固定种子 pass：131,344 → 131,324（−20，17 题）

2026-12-25。接 v31 的 131,344 候选再跑一轮同配置 v21.6 10 s pass
（seed 20261242）；未改 main/latest/默认版本，未推送。

- 输入 `experiments/v31-v21-pass/out.csv`（131,344，SHA `35deec02…b3a4`）。
- 命令：`python3 research/v23-next/lead/v21_pass.py --input experiments/v31-v21-pass/out.csv --outdir experiments/v32-v21-pass --time 10 --seed 20261242 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片（25 题/片）10 并发；
  wall 1,190.0 s，shell time user 163m32s + sys 3m25s（约 10,017 CPU s）。
- 结果 **131,324**，17 题严格改善，合计 **−20 步**，最多 3 步（`scored_0407 155→152`），
  最长 290；`src/verify.py` 与 BigInt 均 1,000/1,000，
  submission SHA-256 `6aac8bc4…94fa0`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，运行汇总 [summary.json](summary.json)。
- 相对 <131,000 还差 **324** 步。
