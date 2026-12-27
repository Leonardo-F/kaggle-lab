# v62 暂时移除目标再补回

v62 与 [v60](../v60-medium/report.md) 同为 v56 输入、中等长度开发集 32 题、单线程每题
10 CPU 秒上限。随机撤掉一至五项输出要求，删去不再必要的计算，使用
[v21 子图搜索](../../../research/v21/NOTICE.md)短时间改变剩余值集合，再尝试接回原有边界
或对缺失的目标做一至三步新推导。只按恢复了所有目标的整题计分。

首次试跑发现暂时撤下的目标有时被其他目标保留，但后续子图改写会把它删掉，导致载入整题时
缺目标的断言失败。已在恢复前显式并回全部暂撤目标并检查可达性，失败试跑不计入结果。
修正后 32 题全部完成。[统计](cuts.csv)中有效切分 21,299 次，恢复后有 5,167 次
整题值数不增加（含重合状态），无严格缩短。[双回放](v62-defer-summary.json) 3,479，
[用时](v62-defer-ledger.csv) 320.1529 CPU 秒。v60 对照 3,478，未跑留出。
研究候选保持 **131,138**，继续以 v60 的增量接续。

```sh
# 赛题目录，先按 v58 生成输入并构建 reference
sh research/v58-exchange/build.sh defer
python research/v58-exchange/run.py --groups docs/reports/v60-medium/cohorts.json --arm defer --time 10 --out experiments/v62-dev/complete
python research/v58-exchange/archive.py --out experiments/v60-ref-131138 docs/reports/v60-medium/v60-ref.csv
```
