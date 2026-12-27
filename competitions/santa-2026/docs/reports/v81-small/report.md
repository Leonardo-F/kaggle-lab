# v81 小初值、短程序百题对照，千题基准 131,130

从 131,155 到 [131,130](../../../submissions/joint-best-per-puzzle-score-131130.csv) 的
20 道改进题中，17 题初值都不超过 34。这是观察结果，不能据此推断全体题改善率。
本次[分组](../../../research/v81-small/cohort.py)要求最大初值不超过 34，
至少 25 个目标，80–125 步，并排除 v78 的开发与留出全部 200 题。
从符合条件的 293 题里，排除生产分层、v58、v60、v63、v70、v78 的开发题后
按题号哈希选 100 题留出。开发集排除上列全部留出组和本轮留出题，
按程序长度最接近逐题配对，距离相同优先未用题，再按题号哈希决胜。
[分组文件](groups.json)中开发 10,455 步，留出 10,460 步。开发集有 24 题此前未用，
76 题已有其他开发试验。63 道预留题也排除了历史留出。

使用 v78 记录的修正 Guide 二进制，单线程每题 8 CPU 秒，组内 9 并发。
[百题 Python 与 BigInt](v81-ref-summary.json) 均为 10,455，实耗 800.5671 CPU 秒。
[逐题](v81-ref-ledger.csv) · [运行哈希](v81-ref-run.json) · [计数](counts.csv)。
未产生严格改善。后续比较固定相同的输入、题号和单题计时，至少两道净胜题，
扣掉最大一项后仍占优才追加留出复核。计时截断会影响重测结果。

## 复现与接续

在本赛题目录重建名单和对照。使用当前修复版的 Guide，实际运行文件的原始源码为 e8d2c20，
在本阶段引用的后续提交中默认候选选择逻辑保持一致。下一步尝试移去连通的若干节点，
不预先指定恢复出口，只要求能再次构造所有目标。

```sh
python research/v81-small/cohort.py
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh guide74
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131130.csv --groups docs/reports/v81-small/groups.json --time 8 --jobs 9 --arm guide74 --out experiments/v81/repro-guide74
```
