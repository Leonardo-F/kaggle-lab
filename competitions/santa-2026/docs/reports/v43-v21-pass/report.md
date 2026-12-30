# v43 v21 10 s pass：131,200 → 131,193（−7，7 题）

2026-12-25。接 v42 的 131,200 候选，再跑一轮 v21.6 10 s（seed 20261253）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v42-v21-pass/out.csv`（131,200，SHA `409cd4f8…dd19`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v42-v21-pass/out.csv --outdir experiments/v43-v21-pass --time 10 --seed 20261253 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,052.2 s，
  shell time user 164m15s + sys 2m45s（约 10,021 CPU s）。
- 结果 **131,193**，7 题各 1 步，合计 **−7 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `726c1316…e737b`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 距 131,000 还有 193 步；要严格低于还需 194 步。
