# v37 v21 10 s pass：131,265 → 131,256（−9，8 题）

2026-12-25。接 v36 的 131,265 候选，再跑一轮 v21.6 10 s（seed 20261247）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v36-v21-variants/out.csv`（131,265，SHA `5fdefd8d…e03b`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v36-v21-variants/out.csv --outdir experiments/v37-v21-pass --time 10 --seed 20261247 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,206.3 s，
  shell time user 163m18s + sys 3m38s（约 10,015 CPU s）。
- 结果 **131,256**，8 题严格改善（合计 **−9 步**，`scored_0800 74→72` 省 2），最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `a10b7665…bf2f`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。距 <131,000 还差 256。
