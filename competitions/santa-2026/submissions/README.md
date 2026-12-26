# Santa 2026 提交 CSV

> **研究候选（不改变 `latest.json` 指针）**：[`joint-best-per-puzzle-score-131155.csv`](joint-best-per-puzzle-score-131155.csv)
> 为 v49 的 131,155 步研究候选（1,000/1,000 Python+BigInt；SHA-256
> `9cdd97c62fdeed534ca7b377c1d7a0f3c282bd693b1287b4053324443024cd53`），
> 来源与逐题改善见 [`docs/reports/v49-v21-variants/report.md`](../docs/reports/v49-v21-variants/report.md)。
> 它尚未替换最早的正式归档；[latest.json](latest.json) 继续指向 131,590 的 V18 报告。

## 当前最佳：131,590（V18 逐题最优归档）

当前**唯一维护**的 Santa 2026 全题最优归档是 [`joint-best-per-puzzle-score-131590.csv`](joint-best-per-puzzle-score-131590.csv)：

- **131,590 步、最长 290 步、1,000 / 1,000 合法**；SHA-256 `1c1a7f3b0670e26ebb062f2a664d2a9ee6a56ea6d75d944d4d8b82ff5afad4c5`。
- 来源：V17 H 132,487 上逐题严格取短，并入新从零 137,031 的 V17 F 续跑 R04–R27（133,287）、H reconnect seed 604753 轮（132,157）以及 Apache-2.0 v21.6 退火器多轮结果。相对 V17 改善 415 题、持平 585 题、0 退化，共省 897 步。
- [latest.json](latest.json) 指向它；正式报告是 [`docs/reports/v18.json`](../docs/reports/v18.json)，优化器与来源见 [`docs/v21-optimizer.md`](../docs/v21-optimizer.md) 与 [`docs/progress.md`](../docs/progress.md)。
- 1,000 题 Python（`src/verify.py`）与 BigInt（`research/joint-search/replay.cjs`）双回放均通过。
- 这是“历史 H + 新从零 + 优化器”的逐题最优混合归档，**不是新的独立从零求解器代际**；目标 130,000 仍未达到。

最终文件复制自研究候选 `experiments/v18-src/v17f/merged-H-r27-v21-pass5.csv`（同名哈希一致），未改任何程序字节。

## 前一代归档（保留）：132,487

V17 的 132,487 归档 [`joint-best-per-puzzle-score-132487.csv`](joint-best-per-puzzle-score-132487.csv) 仍保留在 `submissions/`，作为前一代逐题最优归档（V18 出现后不再被 `latest.json` 指向）。

上一代（V17）Santa 2026 全题最优归档是 [`joint-best-per-puzzle-score-132487.csv`](joint-best-per-puzzle-score-132487.csv)：

- **132,487 步、最长 293 步、1,000 / 1,000 合法**。
- 它是把我们全部自产 Santa 提交 CSV 按题取最短合法程序的结果：**1,000 题逐题最优**，等长时以后列候选（最新 V17 H）为准。
- 结果与 V17 历史融合线 H（原 `joint-hybrid-score-132487.csv`）逐字节相同，SHA-256 `2b276c525df24f996375e3c2a8260ac0366bd3cb54634a9806ff7523e2426fc9`。
- [latest.json](latest.json) 曾指向它（现指向 V18 的 131,590）；正式报告是 [`docs/reports/v17.json`](../docs/reports/v17.json)。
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
