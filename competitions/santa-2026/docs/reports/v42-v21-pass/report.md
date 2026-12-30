# v42 v21 10 s pass：131,212 → 131,200（−12，10 题）

2026-12-25。接 v41 的 131,212 候选，再跑一轮 v21.6 10 s（seed 20261252）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v41-v21-pass/out.csv`（131,212，SHA `cea915a5…f093`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v41-v21-pass/out.csv --outdir experiments/v42-v21-pass --time 10 --seed 20261252 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,050.6 s，
  shell time user 164m3s + sys 2m48s（约 10,010 CPU s）。
- 结果 **131,200**，10 题严格改善，合计 **−12 步**，`scored_0434 101→99`、`scored_0337 116→114`
  各 2 步；最长 290；`src/verify.py` 与 BigInt 1,000/1,000，
  submission SHA-256 `409cd4f8…dd19`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 距 131,000 还有 200 步；要严格低于还需至少 201 步。
