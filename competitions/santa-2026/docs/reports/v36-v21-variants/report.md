# v36 v21 10 s + 历史 value-set variants：131,274 → 131,265（−9，9 题）

2026-12-25。接 v35 的 131,274 候选，在 v21.6 10 s 基础上把 6,934 条历史
value sets 作为 crossover variants 输入（seed 20261246，不扫参）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v35-v21-pass/out.csv`（131,274，SHA `b5ea0feb…c906`）。
- 命令：`python3 research/v23-next/lead/v21_pass.py --input experiments/v35-v21-pass/out.csv --outdir experiments/v36-v21-variants --time 10 --seed 20261246 --jobs 10 --variants-jsonl experiments/v23-next/variants/variants.jsonl`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,169.8 s，
  shell time user 163m21s + sys 3m34s（约 10,015 CPU s）。
- 结果 **131,265**，9 题各 1 步，合计 **−9 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `5fdefd8d…e03b`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 相对 <131,000 还差 **265** 步。
