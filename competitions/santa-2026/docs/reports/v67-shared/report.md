# v67 两条算式分摊新值，千题仍为 131,136

[原型](../../../research/v63-search/shared.cpp)从任意两个互不依赖的根各逆推最多三步，
把根、被替换节点、仍用到的旧操作数、分支私有新值及剩余费用按共同中间值索引。
允许共同部分花一步或两步，要求能从两边都保留的旧值构造。多次改变等长输入图，
长分支只扫描部分锚点，未穷举。每个根在同一键只留至多三个分支选项。

7,031 轮遍历 150,360 个根，做了 35,289,674,642 次索引查询。
排除直接依赖冲突后得到 3,980 对，但共同部分在两个根同时切断后均未能以严格省步
的代价构造，整图尝试数为零。保留 v63 候选，停止这一方向。下次用更短程序分层重测。

沿用 [v63 的固定分组及对照](../v63-search/report.md)。从同一份 131,138 出发，开发集
32 题，每题单线程 30 CPU 秒，9 并发。对照 3,361 → 3,360，960.1739 CPU 秒。
新方法 [计时及双回放](v67-shared-summary.json) 3,361 → 3,361，960.2074 CPU 秒，
[逐题结果](v67-shared-ledger.csv) 中 0 题严格缩短。只计算完整程序合法调度后的步数。
这些是开发集数据，千题得分另行计算。

## 复现与接续

在赛题目录执行。计时停止点可能随机器负载变化，实际输入和工具链产物哈希见
[运行记录](v67-shared-run.json)。先前阶段生成过的相同文件可以复用。

```sh
python research/v58-exchange/archive.py --out experiments/v60-ref-131138 docs/reports/v60-medium/v60-ref.csv
sh research/v58-exchange/build.sh reference
sh research/v63-search/build.sh shared
python research/v58-exchange/run.py --parent experiments/v60-ref-131138/score-131138.csv --groups docs/reports/v63-search/groups.json --time 30 --jobs 9 --arm shared --out experiments/v63/repro-shared
```
