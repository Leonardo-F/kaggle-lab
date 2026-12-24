# v39 v21 10 s pass：131,249 → 131,236（−13，11 题）

2026-12-25。接 v38 的 131,249 候选，再跑一轮 v21.6 10 s（seed 20261249）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v38-v21-pass/out.csv`（131,249，SHA `8126c46a…c89f`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v38-v21-pass/out.csv --outdir experiments/v39-v21-pass --time 10 --seed 20261249 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,241.7 s，
  shell time user 163m19s + sys 3m41s（约 10,020 CPU s）。
- 结果 **131,236**，11 题严格改善，合计 **−13 步**，最多 3 步（`scored_0367 113→110`）；
  最长 290；`src/verify.py` 与 BigInt 1,000/1,000，
  submission SHA-256 `b35d7329…450f`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。距 <131,000 还差 236。
