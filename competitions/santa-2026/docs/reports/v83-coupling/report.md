# v83 按操作数共同出现次数引导搜索，千题 131,130 → 131,129

[原型](../../../research/v68-short/coupling.cpp)定期统计当前图中可移除的操作数对，
优先换入较少与当前操作数同时出现的数，重建则偏向已反复遇到的组合。
用有限长度的散列表和定期减半的计数近似频率，碰撞只影响采样，
实际插入、删除和调度仍在真实图上检查。没有引入第二份解。
[计数](counts.csv)中 60,799,202 次定向尝试有 648,634 次替换成功。
合成回归 5 → 4。仅 [0789](v83-coupling.csv) 在约 2.49 CPU 秒内 118 → 117，
不足以判断普遍优势，未开留出组。下一步在决定接受替换前，模拟它对现有支撑方向的影响。

[完整 CSV](../../../submissions/joint-best-per-puzzle-score-131129.csv) 为 **131,129**，
距严格达标还差 130 步，最长程序 290 步。
[Python](131129-python.json) 和 [BigInt](131129-bigint.json) 均为 1,000/1,000。
[逐题来源](131129-sources.csv)与完整 CSV 均已从差分恢复并逐字节比较。
SHA-256 `c7b380b2486d0a5e9ac23fb51246b21bd1ac87bbf01f715fee2b4fd0d63eb637`。

[小初值组与对照](../v81-small/report.md)以 131,130 为输入，固定 100 题，
每题单线程 8 CPU 秒参数，9 并发。修复后的 Guide 对照为 10,455 → 10,455，实耗 800.5671 CPU 秒。
[试验双回放](v83-coupling-summary.json) 10,455 → 10,454，
800.5031 CPU 秒，[逐题](v83-coupling-ledger.csv)中 1 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v83-coupling-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v83-coupling docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv docs/reports/v78-fresh/v78-ref.csv docs/reports/v83-coupling/v83-coupling.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh coupling
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131130.csv --groups docs/reports/v81-small/groups.json --time 8 --jobs 9 --arm coupling --out experiments/v81/repro-coupling
python research/v58-exchange/smoke.py coupling
cmp experiments/restore-v83-coupling/score-131129.csv submissions/joint-best-per-puzzle-score-131129.csv
```
