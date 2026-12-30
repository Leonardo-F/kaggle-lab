# v45 v21 10 s pass：131,181 → 131,174（−7，7 题）

2026-12-25。接 v44 的 131,181 候选，再跑一轮 v21.6 10 s（seed 20261255）；
未改 main/latest/默认，未推送。

- 输入 `experiments/v44-v21-pass/out.csv`（131,181，SHA `f998776d…48b9`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v44-v21-pass/out.csv --outdir experiments/v45-v21-pass --time 10 --seed 20261255 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,053.2 s，
  shell time user 164m6s + sys 2m49s（约 10,015 CPU s）。
- 结果 **131,174**，7 题各 1 步，合计 **−7 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `8afccec4…3586`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 距 131,000 还有 174 步；要严格低于还需 175 步。
