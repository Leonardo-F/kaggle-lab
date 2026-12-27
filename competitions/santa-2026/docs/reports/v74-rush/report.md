# v74 按批更新数对表，千题仍为 131,131

[原型](../../../research/v68-short/rush.cpp)在一次批次中只把旧数对表用于提出候选和筛选。
每个新增值都在实时集合重新枚举关系、检验可达性，借助当前支持图排除不可删的父节点。
批次结束后重建精确数对表，运行多值重建和投影。使用[修复后的交接](../v74-capture/report.md)。

[统计](counts.csv)共 230,419 批、8,668,170 次替换、1,316,161 次逆向改写，
但 100 道题都未在原输入上缩短。最长 0719 实耗 16.16677 CPU 秒。
不做留出或扩样。下一步将某个共享值设为待淘汰项，按引用次序寻找绕开它的路径。

[固定开发集与对照](../v71-standard/report.md)是 131,133 输入、分层 dev 全 100 题，
每题单线程 15 CPU 秒参数，9 并发。对照 13,013 → 13,012，实耗 1,503.9669 CPU 秒。
[试验双回放](v74-rush-summary.json) 13,013 → 13,013，
1502.9106 CPU 秒，[逐题](v74-rush-ledger.csv)中 0 题严格缩短。
只计完整程序合法调度后的步数。计时截断随机器负载变化，运行指纹见[记录](v74-rush-run.json)。

## 复现与接续

从赛题目录执行。第一行仅恢复截至本阶段的千题成果，后续命令独立重测原型。

```sh
python research/v58-exchange/archive.py --out experiments/restore-v74-rush docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh rush
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm rush --out experiments/v71/repro-rush
```
