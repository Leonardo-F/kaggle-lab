# v40 v21 10 s pass：131,236 → 131,224（−12，12 题）

2026-12-25。接 v39 的 131,236 候选，再跑一轮 v21.6 10 s（seed 20261250）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v39-v21-pass/out.csv`（131,236，SHA `b35d7329…450f`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v39-v21-pass/out.csv --outdir experiments/v40-v21-pass --time 10 --seed 20261250 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,238.7 s，
  shell time user 163m20s + sys 3m42s（约 10,022 CPU s）。
- 结果 **131,224**，12 题各 1 步，合计 **−12 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `c7732f19…2921`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。距 <131,000 还差 224。
