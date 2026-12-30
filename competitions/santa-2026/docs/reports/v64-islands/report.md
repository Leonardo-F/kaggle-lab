# v64 分群保留等长解，千题仍为 131,136

[原型](../../../research/v63-search/islands.cpp)在原图上连带引入 2–6 个相关中间值，
按近期使用频率给旧值加删除权重。每轮用 v21 的闭包和两段短搜索检验可行性，
保存最多 24 个不同的等成本状态，优先从少用的状态重新出发。
28,003 次扰动中有 27,004 次投影到距当前最优一步以内，24,828 次检测到与库中
有区别的等长状态，未得到更短程序。没有跑留出或扩样。下一步试稀疏算术关系表，
减少连续换元的维护成本。

沿用 [v63 的固定分组及对照](../v63-search/report.md)。从同一份 131,138 出发，开发集
32 题，每题单线程 30 CPU 秒，9 并发。对照 3,361 → 3,360，960.1739 CPU 秒。
新方法 [计时及双回放](v64-islands-summary.json) 3,361 → 3,361，960.1722 CPU 秒，
[逐题结果](v64-islands-ledger.csv) 中 0 题严格缩短。只计算完整程序合法调度后的步数。
这些是开发集数据，千题得分另行计算。

## 复现与接续

在赛题目录执行。计时停止点可能随机器负载变化，实际输入和工具链产物哈希见
[运行记录](v64-islands-run.json)。先前阶段生成过的相同文件可以复用。

```sh
python research/v58-exchange/archive.py --out experiments/v60-ref-131138 docs/reports/v60-medium/v60-ref.csv
sh research/v58-exchange/build.sh reference
sh research/v63-search/build.sh islands
python research/v58-exchange/run.py --parent experiments/v60-ref-131138/score-131138.csv --groups docs/reports/v63-search/groups.json --time 30 --jobs 9 --arm islands --out experiments/v63/repro-islands
```
