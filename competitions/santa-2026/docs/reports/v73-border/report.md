# v73 按同时存活值选切点，千题保持 131,131

[原型](../../../research/v68-short/border.cpp)根据实际使用位置计算边界存活值数，
从原程序截取前段，把跨边界使用的值及已实现的目标留作必需输出。
在重写前段后尽量沿用未变节点的原顺序，把新值排到最早使用它的节点之前。
若逻辑图变小却超出 48 寄存器，再在固定成本内变更算术依赖。

[逐题诊断](counts.csv)共 4,715 次切分，0450 降低节点数两次，0774 一次，
均未得到合法短程序。最慢 0774 为 17.53061 CPU 秒，包含最后一次调度。
没有留出或扩样。这版及前一版使用旧的子搜索出口，底层重建先更新最优值时可能漏收，
以上结论只限于实际导出的结果。后续先修复导出，再尝试延后重建全表以加速换元。

[固定开发集与对照](../v71-standard/report.md)是 131,133 输入、分层 dev 全 100 题，
每题单线程 15 CPU 秒参数，9 并发。对照 13,013 → 13,012，实耗 1,503.9669 CPU 秒。
[试验双回放](v73-border-summary.json) 13,013 → 13,013，
1503.8105 CPU 秒，[逐题](v73-border-ledger.csv)中 0 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v73-border-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v73-border docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh border
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm border --out experiments/v71/repro-border
```
