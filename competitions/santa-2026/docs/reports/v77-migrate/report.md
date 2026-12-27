# v77 从私有树的等长和近似解再次搜索，未增加改善

[原型](../../../research/v68-short/migrate.cpp)接收 v76 产生的可行配方，
允许最多多两步。按新节点数量、此前出现次数和新增费用为组合打分，
选择一份作起点，优先在新节点及其相邻的根上重建。搜索后重新尝试合法调度，
失败则退回已有完整程序。除了增加候选回调和独立编译入口，保留 v76 的搜索过程。

[计数](counts.csv)共 9,298 批，280,367 个含新节点的备选组合，
9,014 批启用新起点。6,887 批初次剪枝后仍有额外节点，其中 3,815 批
在本轮结束回到不超过现有节点数的状态。无严格净节省，未扩样。
合成回归题从 5 步缩至 4 步。此阶段与 [v78](../v78-fresh/report.md)
并行，后完成，千题仍为 v78 的 **131,130**。后续转向跟踪新算式。

[固定开发集与对照](../v71-standard/report.md)是 131,133 输入、分层 dev 全 100 题，
每题单线程 15 CPU 秒参数，9 并发。对照 13,013 → 13,012，实耗 1,503.9669 CPU 秒。
[试验双回放](v77-migrate-summary.json) 13,013 → 13,013，
1500.6961 CPU 秒，[逐题](v77-migrate-ledger.csv)中 0 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v77-migrate-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v77-migrate docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv docs/reports/v78-fresh/v78-ref.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh migrate
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm migrate --out experiments/v71/repro-migrate
python research/v58-exchange/smoke.py migrate
```
