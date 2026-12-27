# v80 暂时固定新操作数，得分与对照相同

[原型](../../../research/v68-short/pin.cpp)从尚未出现的可构造数中挑选
有多个潜在使用者的操作数，先付一步费用，临时标为不可删除，在有限的搜索段内
把其他推导改为使用它。解除保护后再次剪枝，只在整图可回放且严格更短时替换。

[计数](counts.csv)共插入 113,466 次，104,280 次无法立即抵消成本。
95,117 次保护结束时该值仍然存在，其中 16,632 次在支撑图中出现至少两个使用位置，
6,524 次回到不超过现任的节点数。合成回归题 5 → 4。
仍只在 0886 找到 [116 步程序](trial.csv)，约 8.81 CPU 秒首次到达。同题等长未换，
未进入留出试验。千题保持 **131,130**。这个方向暂停，后续检验小初值组的整块删除与恢复。

[中等题开发集与对照](../v78-fresh/report.md)使用 131,131 输入，100 题，
每题单线程 30 CPU 秒参数，9 并发。修复后的 Guide 对照为 13,318 → 13,317，实耗 3,000.628 CPU 秒。
[试验双回放](v80-pin-summary.json) 13,318 → 13,317，
3000.6405 CPU 秒，[逐题](v80-pin-ledger.csv)中 1 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v80-pin-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v80-pin docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv docs/reports/v78-fresh/v78-ref.csv
python research/v58-exchange/archive.py --out experiments/v71-guide-131131 docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh pin
python research/v58-exchange/run.py --parent experiments/v71-guide-131131/score-131131.csv --groups docs/reports/v78-fresh/groups.json --time 30 --jobs 9 --arm pin --out experiments/v78/repro-pin
python research/v58-exchange/smoke.py pin
```
