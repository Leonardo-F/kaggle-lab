# v75 逐个改接共享值的使用者，千题保持 131,131

[原型](../../../research/v68-short/retire.cpp)选择被多次使用的旧值，求禁用它后不可达的区域。
从区域中挑选要改变的根，逆推时同时排除旧值及尚依赖它的所有节点。
同一个共享值最多连续尝试 9 次。只有它不再阻塞任何其他值时才直接删除，
其余时候保留新路径并进行全图投影。与一次性清除整个依赖区的重建不同，
这里允许先改接部分使用者。

[计数](counts.csv)中共 8,693,228 次尝试、275,595 次路径改写，
18,829 次移除了选中的旧值。计入新建节点后没有合法净改善，未扩大。
最长 0450 实耗 16.01611 CPU 秒。下一步把私有分支的原始费用分开计算，联合选新配方。

[固定开发集与对照](../v71-standard/report.md)是 131,133 输入、分层 dev 全 100 题，
每题单线程 15 CPU 秒参数，9 并发。对照 13,013 → 13,012，实耗 1,503.9669 CPU 秒。
[试验双回放](v75-retire-summary.json) 13,013 → 13,013，
1502.872 CPU 秒，[逐题](v75-retire-ledger.csv)中 0 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v75-retire-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v75-retire docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh retire
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm retire --out experiments/v71/repro-retire
```
