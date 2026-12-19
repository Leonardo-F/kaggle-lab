# 2026-12-20 · Santa submissions 逐题最优归档与清理

## 结论

在 `research/santa-roadmap` 上检查了 `submissions/` 中的 **10 份完整提交 CSV**（顶层 9 份 + `joint-milestones/` 1 份，共 10,000 条程序），全部通过 `src/verify.py` 的官方 1,000 题回放。

按每题解析后的 JSON 指令列表长度逐题取最短；等长时按输入顺序由后列候选优先（把最新/最好的候选放最后）。`submissions/latest.json` 同步改指这份唯一维护 CSV，并新增正式报告 [v17.json](reports/v17.json)。结果是：

- 新的唯一维护归档为 [`submissions/joint-best-per-puzzle-score-132487.csv`](../submissions/joint-best-per-puzzle-score-132487.csv)。
- **132,487 步、最长 293 步、1,000 / 1,000 合法**，逐字节等于 V17 H 线的
  `joint-hybrid-score-132487.csv`（SHA-256 `2b276c525df24f996375e3c2a8260ac0366bd3cb54634a9806ff7523e2426fc9`）。
- **所有旧 CSV 在每一题都不比 132,487 更短**：每个旧文件都没有任何一题严格优于 H；
  1,000 题中有 391 题只有 H 达到最短，其余 609 题有等长候选，按“后列优先”仍选 H。
- 因此逐题最优合集就是 H 本身，不需要新的程序、也没有改任何题目解法；这是归档去重与整理，不是算法版本。

完整机器可读结果见 [submissions-best-2026-12-20.json](reports/submissions-best-2026-12-20.json)，逐题长度见
[submissions-best-2026-12-20-metrics.csv](reports/submissions-best-2026-12-20-metrics.csv)。

## 逐文件比较（相对逐题最优）

| 旧文件（已从工作区删除） | 步数 | 最长 | 比最优长 | 达到最短 | 与最终程序相同 | 按并列规则选中 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `elf-calculator-independent-v7-score-198388.csv` | 198,388 | 564 | 984 | 16 | 4 | 0 |
| `elf-calculator-independent-v8-score-194444.csv` | 194,444 | 535 | 984 | 16 | 4 | 0 |
| `elf-calculator-independent-v9-score-175604.csv` | 175,604 | 415 | 985 | 15 | 7 | 0 |
| `elf-calculator-merged-v8-v9-score-174884.csv` | 174,884 | 392 | 984 | 16 | 8 | 0 |
| `elf-calculator-independent-v10-score-164306.csv` | 164,306 | 349 | 984 | 16 | 8 | 0 |
| `joint-fresh-score-137137.csv` | 137,137 | 297 | 894 | 106 | 106 | 0 |
| `joint-hybrid-score-136743.csv` | 136,743 | 297 | 867 | 133 | 132 | 0 |
| `joint-hybrid-score-136460.csv` | 136,460 | 297 | 861 | 139 | 139 | 0 |
| `joint-fresh-score-133345.csv` | 133,345 | 294 | 400 | 600 | 555 | 0 |
| `joint-hybrid-score-132487.csv` | 132,487 | 293 | 0 | 1,000 | 1,000 | 1,000 |

- “比最优长”= 该文件严格长于逐题最短的题数；“达到最短”= 与逐题最短等长的题数（含并列）。
- “按并列规则选中”= 采用后列优先后实际写入新 CSV 的题数。
- 全部输入先通过 `src/verify.py`，再按 JSON 指令列表长度比较（不是按 CSV 字节长度）。
- 旧文件没有任何一题能严格改善 132,487；H 相对前一份最新的独立线 F（133,345）是 400 题更短、600 题等长。

## 清理与恢复

已从工作区删除除新归档外的全部提交 CSV，以及 `submissions/joint-milestones/` 下的里程碑 CSV 与其 `rows.csv`、配套 JSON。共有 10 份完整提交 CSV + 1 份 `rows.csv` 被移出工作区。

它们仍保存在清理前提交 `12c4f21` 的 Git 历史中，例如：

```bash
git show 12c4f21:competitions/santa-2026/submissions/joint-hybrid-score-132487.csv > /tmp/h-132487.csv
git ls-tree --name-only 12c4f21 competitions/santa-2026/submissions/
```

需要逐题审计时，也可以直接从该提交取回全部旧 CSV；上面的逐文件比较表与
`docs/reports/submissions-best-2026-12-20-metrics.csv` 保留了逐题长度证据。

## 复现

在当前 `competitions/santa-2026/` 下，从清理前提交取回全部候选到本地新目录后重跑（不恢复到 submissions/）：

```bash
# 所有候选保持原顺序，旧 CSV 仍只存在 Git 历史。
archive=$(mktemp -d)
for file in \
  elf-calculator-independent-v7-score-198388.csv \
  elf-calculator-independent-v8-score-194444.csv \
  elf-calculator-independent-v9-score-175604.csv \
  elf-calculator-merged-v8-v9-score-174884.csv \
  elf-calculator-independent-v10-score-164306.csv \
  joint-fresh-score-137137.csv \
  joint-milestones/joint-hybrid-score-136743.csv \
  joint-hybrid-score-136460.csv \
  joint-fresh-score-133345.csv \
  joint-hybrid-score-132487.csv
do
  mkdir -p "$archive/$(dirname "$file")"
  git show "12c4f21:competitions/santa-2026/submissions/$file" > "$archive/$file"
done
python src/best_of_submissions.py data/puzzles.csv \
  "$archive/elf-calculator-independent-v7-score-198388.csv" \
  "$archive/elf-calculator-independent-v8-score-194444.csv" \
  "$archive/elf-calculator-independent-v9-score-175604.csv" \
  "$archive/elf-calculator-merged-v8-v9-score-174884.csv" \
  "$archive/elf-calculator-independent-v10-score-164306.csv" \
  "$archive/joint-fresh-score-137137.csv" \
  "$archive/joint-milestones/joint-hybrid-score-136743.csv" \
  "$archive/joint-hybrid-score-136460.csv" \
  "$archive/joint-fresh-score-133345.csv" \
  "$archive/joint-hybrid-score-132487.csv" \
  -o "$archive/santa-best.csv" --expect-score 132487

cmp "$archive/santa-best.csv" submissions/joint-best-per-puzzle-score-132487.csv
python src/verify.py data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv
node research/joint-search/replay.cjs data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv
```

`src/best_of_submissions.py` 是归档后处理工具（与 `src/merge_submissions.py` 同类，不进入求解器/检查点指纹）：
它先验证全部输入，再逐题取最短，等长时以后列输入为准；输出先写临时文件并独立回放，验证通过才原子发布。

## 相关产物

- 新维护归档：[joint-best-per-puzzle-score-132487.csv](../submissions/joint-best-per-puzzle-score-132487.csv)
- 逐文件比较与哈希：[submissions-best-2026-12-20.json](reports/submissions-best-2026-12-20.json)
- 逐题长度对照：[submissions-best-2026-12-20-metrics.csv](reports/submissions-best-2026-12-20-metrics.csv)
- 比较/择优工具：[src/best_of_submissions.py](../src/best_of_submissions.py)（测试：`tests/test_best_of_submissions.py`）
- 当前最佳指针：[submissions/latest.json](../submissions/latest.json) → [v17.json](reports/v17.json)
- 原 V17 方案说明：[v17-2026-12-19.md](v17-2026-12-19.md)
