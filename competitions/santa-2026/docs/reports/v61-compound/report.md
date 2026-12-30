# v61 多值同步交换未过中等题门槛

沿用 [v60 的 32 题和计时条件](../v60-medium/report.md)。同时选 1–3 个可由旧值产生的桥接数，
要求两值或三值间存在加减或乘除关系。临时删除这些新关系影响到的旧父节点，逐次检查
剩余节点能否继续导出。支持关系用撤销列表恢复，整组接受后才改写查找表。
每 64 轮复核闭包。沿用 [v21](../../../research/v21/NOTICE.md) 三元组、偶发重建和调度。

[计数](bundles.csv)中共 34,724,252 次尝试，接受 285,378 次单值、32,421 次双值、
197 次三值。2,098 次相对当时状态减少节点，未突破原输入。
[逐题](v61-compound-ledger.csv) 320.171 CPU 秒，[双回放](v61-compound-summary.json) 32/32，
3,479，低于基线的题数为 0。对照 3,478，差 1 步，停止此机制，未跑留出。千题仍为 **131,138**。
下次尝试暂时撤掉一部分目标，重建余图后恢复目标并按完整成本比较。

```sh
# 先按 v58 生成输入和 reference
sh research/v58-exchange/build.sh compound
python research/v58-exchange/run.py --groups docs/reports/v60-medium/cohorts.json --arm compound --time 10 --out experiments/v61-dev/compound
```
