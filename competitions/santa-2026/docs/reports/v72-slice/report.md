# v72 封闭前段的优化未在整题省步

[原型](../../../research/v68-short/slice.cpp)按位数、依赖深度或原次序提取
47%–89% 的计算前段，将后段需要的前段结果设为强制目标。用 v71 的补支撑方法
重写前段，再接回后段，在原题上做闭包、去冗余和 48 寄存器调度。
计时包含最后一次调度，0450 实耗 17.55834 CPU 秒。

[诊断](prefix.csv)共有 5,029 次切分，前段合计 449,972 节点，其中 231,769 个必需输出。
另有 2,169 次全图变化。0218、0450 分别 4 次整图可达值数减少，
但 8 次均未得到符合寄存器上限的严格短解。未跑留出，千题仍为 **131,131**。
下一步在选取区域时考虑原程序的同时存活值数，重连时继承不变节点的原求值次序。

[固定开发集与对照](../v71-standard/report.md)是 131,133 输入、分层 dev 全 100 题，
每题单线程 15 CPU 秒参数，9 并发。对照 13,013 → 13,012，实耗 1,503.9669 CPU 秒。
[试验双回放](v72-slice-summary.json) 13,013 → 13,013，
1503.8183 CPU 秒，[逐题](v72-slice-ledger.csv)中 0 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v72-slice-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v72-slice docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh slice
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm slice --out experiments/v71/repro-slice
```
