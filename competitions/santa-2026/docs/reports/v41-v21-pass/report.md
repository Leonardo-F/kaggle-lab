# v41 v21 10 s pass：131,224 → 131,212（−12，11 题）

2026-12-25。接 v40 的 131,224 候选，再跑一轮 v21.6 10 s（seed 20261251）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v40-v21-pass/out.csv`（131,224，SHA `c7732f19…2921`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v40-v21-pass/out.csv --outdir experiments/v41-v21-pass --time 10 --seed 20261251 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,063.8 s，
  shell time user 163m58s + sys 2m53s（约 10,011 CPU s）。
- 结果 **131,212**，11 题严格改善，合计 **−12 步**，`scored_0972 117→115` 省 2；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `cea915a5…f093`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。距 <131,000 还差 212。
