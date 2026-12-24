# v48 v21 10 s + 刷新 value-set variants：131,164 → 131,157（−7，6 题）

2026-12-25。接 v47 的 131,164 候选，先用全部归档重建新的 value-set variants 池
（1335 个 id,program CSV、245.5 MB、114,477 行；`build_pool.py`），再用 v21.6 10 s
+ 新池跑一轮（seed 20261258）；未改 main/latest/默认，未推送。

- 新池：11,562 条（含 legacy 2,292）、990 题；筛选后 **6,979 条 / 990 题**
  （`experiments/v48-v21-variants/variants.jsonl`，SHA-256 `c18d3de3…1ff7`；
  manifest 副本 [pool_manifest.json](pool_manifest.json)）。
- 输入 `experiments/v47-v21-pass/out.csv`（131,164，SHA `f213500d…7cd9`）。
- 命令：`python3 research/v23-next/lead/v21_pass.py --input experiments/v47-v21-pass/out.csv --outdir experiments/v48-v21-variants --time 10 --seed 20261258 --jobs 10 --variants-jsonl experiments/v48-variants/variants.jsonl`；
  `--cpu --threads 1 --multi-temp`，40 分片 10 并发；wall 1,053.5 s，
  shell time user 164m0s + sys 2m53s（约 10,013 CPU s）。
- 结果 **131,157**，6 题严格改善、合计 **−7 步**，`scored_0797 71→69` 省 2；最长 290；
  `src/verify.py` 与 BigInt 1,000/1,000，submission SHA-256 `07ccc6fd…7e68`。
- 逐题 [improved.csv](improved.csv)，双回放 [python.json](python.json) /
  [bigint.json](bigint.json)，汇总 [summary.json](summary.json)。
