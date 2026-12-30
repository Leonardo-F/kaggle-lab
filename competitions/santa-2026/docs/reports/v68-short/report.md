# v68 短程序开发集，千题 131,136 → 131,135

选题参考 v31–v49 已产出的 improved.csv。短程序在历史后期仍有改善，
故只以当前长度和官方题面数值分组，不按历史获胜题号挑样本。
[分组代码](../../../research/v68-short/groups.py)从 v63 的 131,136 选取长度 45–124、
目标二进制位数中位数小于 30 的 233 题。按题号哈希排序，开发和留出组排除
v58、v60、v63 既有开发及留出题，分别 40 题，余下 153 题。[名单](groups.json)。

新原型和对照从同一份 131,136 程序开始，每题单进程单线程，15 CPU 秒，9 并发。
[对照](v68-ref-summary.json)为 v21.6 multi-temp，合计 600.2152 CPU 秒。
[逐题统计](v68-ref-ledger.csv)中仅 0749 严格改善，85 → 84，40 题 3,886 → 3,885。
对照胜题[差分](v68-ref.csv)合并，千题本地总步数 **131,135**，最长 290。
[Python](131135-python.json) / [BigInt](131135-bigint.json) 均通过 1,000 题，
[逐题来源和程序哈希](131135-sources.csv)。CSV SHA-256
`e1d2fc4d9ff4263338907c391874e13ada748cd1a173f51e1b3272828ad3b7c5`。
距严格小于 131,000 还需 136 步。保留原文件和默认设置，未提交 Kaggle。
下一步用相同预算测试快速更换多步推导的方法。

## 复现

赛题目录下，先用以下命令从入库差分恢复完整成果。重新计时受机器影响，不是恢复所必需。

```sh
python research/v58-exchange/archive.py --out experiments/v68-ref-131135 docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv
python research/v68-short/groups.py
sh research/v58-exchange/build.sh reference
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131136.csv --groups docs/reports/v68-short/groups.json --time 15 --jobs 9 --arm reference --out experiments/v68/repro-reference
```
