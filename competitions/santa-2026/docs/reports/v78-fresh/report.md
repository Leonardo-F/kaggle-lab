# v78 未用于近期试验的中等题，千题 131,131 → 131,130

使用 [v71](../v71-standard/report.md) 合并的 131,131（哈希见其千题回执）。
[名单生成](../../../research/v68-short/fresh.py)排除生产分层和 v58、v60、v63、v70
的开发及留出名单并集共 385 题。其余题中取原程序 60–195 步，目标值二进制
位数中位数 16–55 的题。用现有程序和初值中满足和或积仍在集合中的无序对数
减原始步数估算冗余，限定小于 30。符合条件的 242 题按题号哈希预选 200 题，
按长度相邻配对后以哈希位决定组别。[名单](groups.json)含 100 题开发（13,318 步）、
100 题留出（13,314 步）和 42 题预留。这里的未用仅针对上述名单，历史千题搜索包含这些题。

开发集各臂使用同一输入，单线程每题 30 CPU 秒，组内 9 并发，按子进程计时。
对照使用修复内部短解捕获后的 [Guide](../../../research/v68-short/guide.cpp)，
编译时源码位于 e8d2c20，二进制另名 guide74 以保留原实验。
[试验双回放](v78-ref-summary.json) 13,318 → 13,317，实耗 3,000.628 CPU 秒。
[运行记录](v78-ref-run.json) · [逐题](v78-ref-ledger.csv) · [计数](counts.csv)。
按调度后的合法步数计算，只有 0886 从 117 降至 116。后续新方法需要至少两道净胜题，
且扣除最大一项后仍优于此对照，再开留出集复核。

只合入[严格改进](v78-ref.csv)。千题 [CSV](../../../submissions/joint-best-per-puzzle-score-131130.csv)
**131,130**，达标还需 131 步。两种回放各 1,000/1,000，最长 290 步。
[Python](131130-python.json) · [BigInt](131130-bigint.json) · [逐题来源](131130-sources.csv)。
SHA-256 `598e92a1339cf1f73bbe213542d0b7925153cda003c62ea4dd22a3f433e14c8f`。未改正式指针或默认求解器。

## 复现与接续

在赛题目录执行。前两行按差分恢复输入和输出，随后可重建名单和重测对照。
搜索按 CPU 时间截断，重测可能有差异。下一组跟踪刚发生的换元产生的其他算式机会。

```sh
python research/v58-exchange/archive.py --out experiments/v71-guide-131131 docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
python research/v58-exchange/archive.py --out experiments/restore-v78-ref docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv docs/reports/v78-fresh/v78-ref.csv
cmp experiments/restore-v78-ref/score-131130.csv submissions/joint-best-per-puzzle-score-131130.csv
python research/v68-short/fresh.py
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh guide74
python research/v58-exchange/run.py --parent experiments/v71-guide-131131/score-131131.csv --groups docs/reports/v78-fresh/groups.json --time 30 --jobs 9 --arm guide74 --out experiments/v78/repro-guide74
```
