# v65 预编译算术关系，千题仍为 131,136

[原型](../../../research/v63-search/palette.cpp)每轮选取活跃值、与活跃值有多条关系的备选值，
以及一小批可以成对补齐现有等式的新值。先计算稀疏算术关系，换入一个或两个备选值后，
逐级尝试删掉可替代的父节点，按增量更新关系计数。每 512 次循环做一次全图投影。
在每轮结束时复核计数与可达性。

初跑将自乘关系误标为编号 6，导致删除失效节点时超时，已停止并保留失败目录。
修正为编号 5，增加边数、槽位和关系种类断言，0340 的 3 秒检查通过后全组从头重测，
失败运行不计入统计。1,279 轮共试 138,326,011 次，接受 3,143,645 次，
含双值 132,118 次。相对中间状态下降 11,662 次，没有突破输入。不扩样。
接续方向是允许暂时缺少一个节点的支持关系，搜索过程中逐步还原。

沿用 [v63 的固定分组及对照](../v63-search/report.md)。从同一份 131,138 出发，开发集
32 题，每题单线程 30 CPU 秒，9 并发。对照 3,361 → 3,360，960.1739 CPU 秒。
新方法 [计时及双回放](v65-palette-summary.json) 3,361 → 3,361，960.2159 CPU 秒，
[逐题结果](v65-palette-ledger.csv) 中 0 题严格缩短。只计算完整程序合法调度后的步数。
这些是开发集数据，千题得分另行计算。

## 复现与接续

在赛题目录执行。计时停止点可能随机器负载变化，实际输入和工具链产物哈希见
[运行记录](v65-palette-run.json)。先前阶段生成过的相同文件可以复用。

```sh
python research/v58-exchange/archive.py --out experiments/v60-ref-131138 docs/reports/v60-medium/v60-ref.csv
sh research/v58-exchange/build.sh reference
sh research/v63-search/build.sh palette
python research/v58-exchange/run.py --parent experiments/v60-ref-131138/score-131138.csv --groups docs/reports/v63-search/groups.json --time 30 --jobs 9 --arm palette --out experiments/v63/repro-palette
```
