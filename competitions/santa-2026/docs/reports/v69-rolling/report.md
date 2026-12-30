# v69 多条搜索轨迹交换，131,135 → 131,134

[原型](../../../research/v68-short/rolling.cpp)维护四条闭合的搜索轨迹，
允许比当前最短多 0、1、2、3 个中间值。重建时优先试近期频繁使用的父节点，
避免反复挑同一个根。每段结束后若符合另一条轨迹的成本限制则尝试交换，
长时间回不到等长的轨迹从低成本轨迹重新出发。
复用 v63 的逆向换元和 v21 重建。7,440 轮中交换 18,891 次，
其中 2,358 次有至少 14 个不同值。

本次仅 0142 从 112 降至 111。和对照各省一步，没有稳定优势，不跑留出。
将[新程序](v69-rolling.csv)补入 v68 对照，千题本地总步数 **131,134**。
[Python](131134-python.json) / [BigInt](131134-bigint.json) 均为 1,000/1,000，
[逐题来源](131134-sources.csv)。SHA-256
`10f60bdfac9691b345f9370b06340dc9ca1002e5123c501bd9dec64a64ad8742`。
接下来测试对支持关系的快速定向变换。

固定 [v68 名单和对照](../v68-short/report.md)。两臂均从 131,136 起步，
40 题单线程每题 15 CPU 秒，9 并发。对照 3,886 → 3,885，600.2152 CPU 秒。
[本组双回放](v69-rolling-summary.json) 3,886 → 3,885，
600.1753 CPU 秒，[逐题](v69-rolling-ledger.csv)中有 1 题严格缩短。
只统计完整程序的合法步数。计时截断随机器负载变化，运行指纹见[记录](v69-rolling-run.json)。

## 复现与接续

从赛题目录执行。首行只用入库程序差分恢复包含对照胜题的千题成果。后续命令单独重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v69-rolling docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh rolling
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131136.csv --groups docs/reports/v68-short/groups.json --time 15 --jobs 9 --arm rolling --out experiments/v68/repro-rolling
```
