# v76 共享节点与私有树联合重建，千题仍为 131,131

[原型](../../../research/v68-short/skeleton.cpp)保留初值、目标及被多次使用的节点作为公共操作数，
其余运算划入各根的私有树。以每棵树的原始节点数为费用，枚举至多三项额外操作的逆推配方，
尝试禁用一个共享根，先用不超费的配方闭包。若目标仍不可达，才为少数额外操作付费。
对实际需要的目标递归取回配方并按数值去重。深层操作有部分抽样，选择顺序会影响结果。

[计数](counts.csv)共 30,098 次建图，26,690,706 条候选配方，
834,920 次能恢复目标，其中 809,030 次选到不同配方，未做跨轮去重。
没有一次费用低于现有程序。独立合成题上通过短解路径，5 → 4，双回放一致。
没有扩样。下次利用已经构造的不同配方选取等长或暂时多一两步的新起点。

[固定开发集与对照](../v71-standard/report.md)是 131,133 输入、分层 dev 全 100 题，
每题单线程 15 CPU 秒参数，9 并发。对照 13,013 → 13,012，实耗 1,503.9669 CPU 秒。
[试验双回放](v76-skeleton-summary.json) 13,013 → 13,013，
1500.5921 CPU 秒，[逐题](v76-skeleton-ledger.csv)中 0 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v76-skeleton-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v76-skeleton docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh skeleton
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm skeleton --out experiments/v71/repro-skeleton
python research/v58-exchange/smoke.py skeleton
```
