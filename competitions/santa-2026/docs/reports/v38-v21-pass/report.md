# v38 v21 10 s pass：131,256 → 131,249（−7，7 题）

2026-12-25。接 v37 的 131,256 候选，再跑一轮 v21.6 10 s（seed 20261248）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v37-v21-pass/out.csv`（131,256，SHA `a10b7665…bf2f`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v37-v21-pass/out.csv --outdir experiments/v38-v21-pass --time 10 --seed 20261248 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,243.8 s，
  shell time user 163m17s + sys 3m44s（约 10,021 CPU s）。
- 结果 **131,249**，7 题各 1 步，合计 **−7 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `8126c46a…c89f`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。距 <131,000 还差 249。
