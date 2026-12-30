# v31 v21 10 s 固定种子 pass：131,362 → 131,344（−18，16 题）

2026-12-25。接 v28 的 131,362 候选，再跑一轮同配置的 v21.6 10 s pass
（seed 20261241，不扫参）；未改 main/latest/默认版本，未推送。

- 输入 `experiments/v28-v21-pass/out.csv`（131,362，SHA `b6087bf0…8221`）。
- 命令：`python3 research/v23-next/lead/v21_pass.py --input experiments/v28-v21-pass/out.csv --outdir experiments/v31-v21-pass --time 10 --seed 20261241 --jobs 10`；
  `--cpu --threads 1 --multi-temp`，40 分片（25 题/片）10 并发；
  wall 1,211.3 s，shell time user 163m23s + sys 3m35s（约 10,020 CPU s）。
- 结果 **131,344**，16 题严格改善，合计 **−18 步**，最多 3 步（`scored_0077 104→101`），
  最长 290；`src/verify.py` 与 BigInt 均 1,000/1,000，
  submission SHA-256 `35deec02…b3a4`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，运行汇总 [summary.json](summary.json)。
- 相对 <131,000 还差 344 步。再跑一次 archive 扫描没有更短项（仅同批 out）。
- 仍只有常规 v21 正收益；v30 union-topK 是求解超时（非反证），无新结构机制通过 dev。
