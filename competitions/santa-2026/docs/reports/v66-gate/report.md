# v66 暂停一个节点的推导，0787 等长不换

[新搜索](../../../research/v63-search/gate.cpp)临时把一个缺推导的中间值或目标视为已知，
在条件闭包上删除冗余节点并继续换元。只要另一个不可达值能够恢复整图，
便可将缺口转移给它。最后移除临时初值，从真实可达部分逆推缺失的算式。
若无法恢复则退回完整图。复用 v63 的单根逆推，未改变其独立入口行为。

89,579 次条件搜索中，转移 172,882 次，恢复 40,683 次。0787 从 98 步降至 97 步，
和 v63 已有程序等长。[本次试验差分](trial.csv)不进入千题候选。
与对照总步数相同，没有独立优势，不扩样。千题维持 131,136。
后续检验两个不同根共用一个新值的联合成本。

沿用 [v63 的固定分组及对照](../v63-search/report.md)。从同一份 131,138 出发，开发集
32 题，每题单线程 30 CPU 秒，9 并发。对照 3,361 → 3,360，960.1739 CPU 秒。
新方法 [计时及双回放](v66-gate-summary.json) 3,361 → 3,360，960.1704 CPU 秒，
[逐题结果](v66-gate-ledger.csv) 中 1 题严格缩短。只计算完整程序合法调度后的步数。
这些是开发集数据，千题得分另行计算。

## 复现与接续

在赛题目录执行。计时停止点可能随机器负载变化，实际输入和工具链产物哈希见
[运行记录](v66-gate-run.json)。先前阶段生成过的相同文件可以复用。

```sh
python research/v58-exchange/archive.py --out experiments/v60-ref-131138 docs/reports/v60-medium/v60-ref.csv
sh research/v58-exchange/build.sh reference
sh research/v63-search/build.sh gate
python research/v58-exchange/run.py --parent experiments/v60-ref-131138/score-131138.csv --groups docs/reports/v63-search/groups.json --time 30 --jobs 9 --arm gate --out experiments/v63/repro-gate
```
