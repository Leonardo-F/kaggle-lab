# v82 删除连通块后恢复可达性，百题无净改善

[原型](../../../research/v68-short/isolate.cpp)选取 2–5 个相邻且不属于目标的中间值，
暂时禁止推导它们，计算仍可达的数。按不可达区域的边界情况选取恢复点，
用逆运算从可达部分递增生成支撑，直到全部目标可达。允许丢弃仍缺失而已无需恢复的旧节点。
未恢复的操作全部回滚。新集合重新检查闭包和合法调度。

[计数](counts.csv)中 4,094,486 组删除有 9,603 次恢复，额外丢弃了 20 个无需恢复的节点。
2,253 次相对于中途状态节点变少，仍没有合法程序比输入短。合成题 5 → 4。
不扩样。此时千题 131,130。后续考察单个操作数的替换能否产生罕见的共同可用组合。

[小初值组与对照](../v81-small/report.md)以 131,130 为输入，固定 100 题，
每题单线程 8 CPU 秒参数，9 并发。修复后的 Guide 对照为 10,455 → 10,455，实耗 800.5671 CPU 秒。
[试验双回放](v82-isolate-summary.json) 10,455 → 10,455，
800.5763 CPU 秒，[逐题](v82-isolate-ledger.csv)中 0 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v82-isolate-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v82-isolate docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv docs/reports/v78-fresh/v78-ref.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh isolate
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131130.csv --groups docs/reports/v81-small/groups.json --time 8 --jobs 9 --arm isolate --out experiments/v81/repro-isolate
python research/v58-exchange/smoke.py isolate
```
