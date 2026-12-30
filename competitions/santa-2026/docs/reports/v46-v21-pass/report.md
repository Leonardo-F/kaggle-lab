# v46 v21 10 s pass：131,174 → 131,169（−5，5 题）

2026-12-25。接 v45 的 131,174 候选，再跑一轮 v21.6 10 s（seed 20261256）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v45-v21-pass/out.csv`（131,174，SHA `8afccec4…3586`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v45-v21-pass/out.csv --outdir experiments/v46-v21-pass --time 10 --seed 20261256 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,055.4 s，
  shell time user 164m17s + sys 2m48s（约 10,025 CPU s）。
- 结果 **131,169**，5 题各 1 步，合计 **−5 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `708f7e8b…f18e`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 距 131,000 还有 169 步；要严格低于还需 170 步。
