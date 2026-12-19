# Santa 2026 提交 CSV

当前**唯一维护**的 Santa 2026 全题最优归档是 [`joint-best-per-puzzle-score-132487.csv`](joint-best-per-puzzle-score-132487.csv)：

- **132,487 步、最长 293 步、1,000 / 1,000 合法**。
- 它是把我们全部自产 Santa 提交 CSV 按题取最短合法程序的结果：**1,000 题逐题最优**，等长时以后列候选（最新 V17 H）为准。
- 结果与 V17 历史融合线 H（原 `joint-hybrid-score-132487.csv`）逐字节相同，SHA-256 `2b276c525df24f996375e3c2a8260ac0366bd3cb54634a9806ff7523e2426fc9`。
- [latest.json](latest.json) 指向它；正式报告是 [`docs/reports/v17.json`](../docs/reports/v17.json)。
- 1,000 题 Python（`src/verify.py`）与 BigInt（`research/joint-search/replay.cjs`）双回放均通过。

逐文件比较、逐题长度和复现命令见 [submissions-best-2026-12-20.md](../docs/submissions-best-2026-12-20.md) 与 [机器可读结果](../docs/reports/submissions-best-2026-12-20.json)。

## 逐题最优比较的结论

在清理前，`submissions/` 里共有 10 份完整提交 CSV。对每份文件与 132,487 逐题比较：

- 旧文件没有任何一题严格短于 132,487；`joint-fresh-score-133345.csv`（V17 F）是 400 题长、600 题等长，其余旧文件全部更长或持平。
- 逐题最短的并集仍是 132,487；1,000 题中有 391 题只有 H 达到最短，609 题有等长候选，按“后列优先”均取 H。
- 所以新文件就是 H 的副本改名，不是新的算法版本，也没有改动任何程序。

## 清理与历史 CSV 的恢复

2026-12-20 清理时移出工作区：10 份完整的旧提交 CSV（V7、V8、V9、V8+V9 混合、V10、F0 137,137、H0 136,460、136,743 里程碑、F 133,345、H 132,487）以及 `joint-milestones/` 下的 `rows.csv` 和 JSON 元数据。它们都保存在清理前提交 `12c4f21` 的 Git 历史中，需要时可恢复：

```bash
git show 12c4f21:competitions/santa-2026/submissions/elf-calculator-independent-v10-score-164306.csv > /tmp/v10.csv
git ls-tree --name-only 12c4f21 competitions/santa-2026/submissions/
```

## 重新生成逐题最优（从清理前状态）

```bash
cd competitions/santa-2026
git worktree add /tmp/santa-preclean 12c4f21   # 或直接从 Git 历史取回旧 CSV
python src/best_of_submissions.py data/puzzles.csv \
  submissions/elf-calculator-independent-v7-score-198388.csv \
  submissions/elf-calculator-independent-v8-score-194444.csv \
  submissions/elf-calculator-independent-v9-score-175604.csv \
  submissions/elf-calculator-merged-v8-v9-score-174884.csv \
  submissions/elf-calculator-independent-v10-score-164306.csv \
  submissions/joint-fresh-score-137137.csv \
  submissions/joint-milestones/joint-hybrid-score-136743.csv \
  submissions/joint-hybrid-score-136460.csv \
  submissions/joint-fresh-score-133345.csv \
  submissions/joint-hybrid-score-132487.csv \
  -o /tmp/santa-best.csv --expect-score 132487
python src/verify.py data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv
node research/joint-search/replay.cjs data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv
```

`src/best_of_submissions.py` 是归档后处理工具：先验证全部输入，逐题取最短，等长时后列优先；输出先写临时文件、独立回放通过才原子发布。它不属于求解器，也不在检查点指纹内。

## 更早的文件

263,575 到 270,771 的 9 份 `elf-calculator-score-*.csv` 已移出工作区，原文保存在提交 `64db409` 中，需要时按原名取回：

```bash
git show 64db409:competitions/santa-2026/submissions/elf-calculator-score-263575.csv > /tmp/263575.csv
```
