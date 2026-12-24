# v47 v21 10 s pass：131,169 → 131,164（−5，5 题）

2026-12-25。接 v46 的 131,169 候选，再跑一轮 v21.6 10 s（seed 20261257）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v46-v21-pass/out.csv`（131,169，SHA `708f7e8b…f18e`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v46-v21-pass/out.csv --outdir experiments/v47-v21-pass --time 10 --seed 20261257 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,052.1 s，
  shell time user 164m12s + sys 2m45s（约 10,017 CPU s）。
- 结果 **131,164**，5 题各 1 步，合计 **−5 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `f213500d…7cd9`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 距 131,000 还有 164 步；要严格低于还需 165 步。
