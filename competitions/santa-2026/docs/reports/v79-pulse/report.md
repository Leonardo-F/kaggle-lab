# v79 先查换元后产生的新支撑，百题与对照持平

[原型](../../../research/v68-short/pulse.cpp)在替换成功后检查新操作数与所有现存值组成的算式。
将当前至少有两条支撑且近期没检查过的候选放进短队列，弹出时复核值、槽位和当前关系。
优先对受影响的相邻节点调用重建。Guide 增加指定候选值的入口，无参数时保留原选择逻辑。

[计数](counts.csv)共 12,096,413 次扫描，取出 79,004,118 个候选，
7,326,343 次跟进替换成功。仅在 0886 上找到 [116 步程序](trial.csv)，
该次搜索在约 6.57 CPU 秒首次找到，v78 对照同题约 27.44 秒。单题耗时不能证明
普遍加速。与对照同题同分，程序字节不同，按等长不换规则保留原程序，千题仍为 **131,130**。
合成回归题 5 → 4。未开留出。下一步主动支付新操作数的费用并暂时禁止删除它。

[中等题开发集与对照](../v78-fresh/report.md)使用 131,131 输入，100 题，
每题单线程 30 CPU 秒参数，9 并发。修复后的 Guide 对照为 13,318 → 13,317，实耗 3,000.628 CPU 秒。
[试验双回放](v79-pulse-summary.json) 13,318 → 13,317，
3000.6211 CPU 秒，[逐题](v79-pulse-ledger.csv)中 1 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v79-pulse-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v79-pulse docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv docs/reports/v78-fresh/v78-ref.csv
python research/v58-exchange/archive.py --out experiments/v71-guide-131131 docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh pulse
python research/v58-exchange/run.py --parent experiments/v71-guide-131131/score-131131.csv --groups docs/reports/v78-fresh/groups.json --time 30 --jobs 9 --arm pulse --out experiments/v78/repro-pulse
python research/v58-exchange/smoke.py pulse
```
