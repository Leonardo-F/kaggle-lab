# v35 v21 10 s 固定种子 pass：131,282 → 131,274（−8，8 题）

2026-12-25。接 v34 的 131,282 候选，再跑一轮同配置 v21.6 10 s pass
（seed 20261245）；未改 main/latest/默认，未推送。

- 输入 `experiments/v34-v21-pass/out.csv`（131,282，SHA `507b1928…c3b0`）。
- `python3 research/v23-next/lead/v21_pass.py --input experiments/v34-v21-pass/out.csv --outdir experiments/v35-v21-pass --time 10 --seed 20261245 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,169.2 s，
  shell time user 163m26s + sys 3m29s（约 10,015 CPU s）。
- 结果 **131,274**，8 题严格改善（各 1 步），合计 **−8 步**；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `b5ea0feb…c906`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
- 相对 <131,000 还差 **274** 步。本轮收益从前几轮 18–21 步降到 8 步，下一轮改跑
  variants-jsonl（历史 value sets 作 crossover）而不只是普通 pass。
