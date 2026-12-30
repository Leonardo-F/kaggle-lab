# v28 v21 10 s 固定种子 pass：131,391 → 131,362（−29，28 题）

2026-12-24。接 v27 harvest 的 131,391 候选，按上一轮计划跑一轮常规 v21.6 优化器；
未改默认版本、`submissions/latest.json`、main，未提交 Kaggle，未推送。

- 输入：`experiments/v27-harvest/merged-v27-best-131391.csv`（131,391，
  SHA-256 `80e41173…cd92f`）。
- 命令（在 `competitions/santa-2026`，原 `research/v23-next/lead/v21_pass.py` 不改）：
  `python3 research/v23-next/lead/v21_pass.py --input experiments/v27-harvest/merged-v27-best-131391.csv --outdir experiments/v28-v21-pass --time 10 --seed 20261240 --jobs 10`
- seed **20261240**（固定新种子，不扫参）、`--time 10`、`--cpu`、`--threads 1`、
  `--multi-temp`，40 个 25 题分片、10 并发；wall 1,238.1 s，shell `time`
  user 163m15s + sys 3m43s（约 10,018 CPU s，含启动）。
- 结果：**131,362**，28 题严格改善、合计 **−29 步**（最多 2 步：`scored_0704 114→112`），
  最长 290；`src/verify.py` 与 BigInt replay 均 1,000/1,000，
  submission SHA-256 `b6087bf0…8221`。
- 再扫 1,219 个 archive CSV / 877 个程序文件，没有更短项（先收割后无遗漏）。
- 逐题改善：[improved.csv](improved.csv)；回放回执：[python.json](python.json)、
  [bigint.json](bigint.json)；运行汇总 [summary.json](summary.json)
  （`input_score=131391, score=131362, improved=28, saved=29, seen=1000, missing=[]`）。

这轮只是一次常规 v21 pass，不是新结构假设的验证；相对 <131,000 还差 **362 步**。
v26 的 blocked-hub check 仍封存；新结构假设（两个新中间值）在 v29 单独冻结 dev/check。
