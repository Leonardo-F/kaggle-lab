# v44 v21 10 s pass：131,193 → 131,181（−12，10 题）

2026-12-25。接 v43 的 131,193 候选，再跑一轮 v21.6 10 s（seed 20261254）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v43-v21-pass/out.csv`（131,193，SHA `726c1316…e737b`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v43-v21-pass/out.csv --outdir experiments/v44-v21-pass --time 10 --seed 20261254 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,055.2 s，
  shell time user 164m15s + sys 2m46s（约 10,021 CPU s）。
- 结果 **131,181**，10 题严格改善，合计 **−12 步**，`scored_0909 114→112`、`scored_0215 166→164`
  各 2 步；最长 290；`src/verify.py` 与 BigInt 1,000/1,000，
  submission SHA-256 `f998776d…48b9`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 距 131,000 还有 181 步；要严格低于还需 182 步。
