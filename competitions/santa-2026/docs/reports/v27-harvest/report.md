# v27 harvest：归档收割两步，研究候选 131,391

2026-12-24。沿用 `research/santa-roadmap`，在 v26 dev gate 失败后先做 P0 的
零假设收割：不改求解器、不跑新搜索、不碰正式指针。

- 基线：`experiments/v23-next/merged-v23-best-131390.csv`（131,393，
  SHA-256 `2851f5b1…0968`）。
- 扫描 `experiments/`、`docs/`、`research/` 下 1,219 个 CSV、877 个带
  `id,program` 的程序文件；只接受严格更短且能 `algorithms.common.replay` 的候选。
- 仅找到 v26 dev v21 对照的两步：`scored_0426 138→137`、`scored_0335 179→178`；
  来源均是 `experiments/v26-blocked-hub/dev/v21-work/<id>.out.csv`
  （v21.6、seed 20261225、`--cpu --time 10 --threads 1 --multi-temp`）。
  其余归档没有更短项。`files_scanned=1219`、`program_files=877`、`wins=2`。
- 新候选：`experiments/v27-harvest/merged-v27-best-131391.csv`，
  **131,391**，最长 290，SHA-256 `80e41173…cd92f`；
  `src/verify.py` 与 BigInt replay 均 1,000/1,000，两份 `submission_sha256` 一致。
- 机器可读：[summary.json](summary.json)；回执在 `experiments/v27-harvest/`。
  发布指针（`submissions/latest.json`）仍指正式 131,590 归档，未改。

**这不是新机制**：v26 的 blocked-hub 假设仍是 dev 失败、check 未运行；本步只把
已经产生并双回放过、但在 v26 失败后未合并的两步 v21 合法改善接入研究候选链。

复现：`python research/v27-harvest/harvest.py`。
