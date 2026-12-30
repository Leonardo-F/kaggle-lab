# v29 two-new-value：等长中间态后再加一个新值，dev 失败

2026-12-24，`research/santa-roadmap` worktree。baseline 候选 **131,362**
（`experiments/v28-v21-pass/out.csv`，SHA-256 `b6087bf0…8221`）。预研新机制：v26
单个新中间值全部失败后，允许先经过**一个等长的、无环的 new-h 中间态**，再用第二个
新值达到严格变短；两个新值全部按值图节点计成本。**dev 失败，未运行 check，停止。**

## 输入与冻结

- 本轮从未被此前结构实验取过的余池（336：independent 11 / bands 26 / compact 299）按
  `SHA-256("santa-v29-two-value-v1|" + id)` 分层排序：dev/check 各 16 题（4/4/8）。
  `research/v29-two-value/freeze.json`（SHA `2c260007…48aa`）；check 未解锁、未运行。
- 输入 131,362 候选与 V19 137,031 从零（`experiments/v19-full/v19.csv`，SHA `4bd4c2ce…0621`）
  均逐题 `common.replay` 通过。四臂旧结果是历史；本轮只比较
  **single-new 对照**（v26 单 new-h 搜索，第一段）与 **two-new**（第一段 + 等长 frontier
  第二段），同 **20 CPU s/题**上限（硬 24）。
- v26 旧 dev 上的设计诊断（不计门槛）：1.19M 候选中有 349 个等长、无环的 frontier
  值图（−level），在 335 个可调度的 frontier 上各给 1.5 CPU s 做第二段搜索，0 胜。
  这提示第二段值得在原样冻结的新 dev 上检验一次，但不把旧 dev 当本轮结果。

## 协议与结果

1. **single-new 控制**：同一 `hub.Search`（v26），只做第一段；16 题共 **686,803** 个
   完整图候选，全部枚举完毕，**0 个**严格更短。CPU 合计 13.52 s，最大 2.55 s/题。
2. 第一段的**等长 frontier**：16 题共 **190** 个无环等长值图（其中 1 题 0 个），全部
   经过原调度器得到合法程序，全部进入第二段。
3. **two-new 完整**：对每个 frontier 用余下预算做一次 one-new-h 搜索，第二段共
   **7,307,746** 个完整图候选，**0 个**严格更短；`second_wins=0`。
   总 CPU 149.52 s，最大 20.000972 s/题（略超 20 s 目标，硬 24 s 内；其余有 frontier
   的题大多耗到 20 s；两条 arm 的 16/16 Python+BigInt 双回放一致）。

| arm | 总分 | 相对 H | 严格胜题 | 验证 | 最大 CPU |
|---|---:|---:|---:|---:|---:|
| single-new | 1,777 | 0 | 0 | 16/16 | 2.555 |
| two-new | 1,777 | 0 | 0 | 16/16 | 20.001 |

- gate：`net_saved_two_vs_single=0`（要求 ≥4）、`strict_wins=0`（要求 ≥2）、
  `after_removing_largest=0`（要求 ≥1）、`qualified_wins_using_two_new_values=0`；
  `all_valid=true`、`budget_ok=true`。**pass=false，check 未运行**。
- **失败点**：1) 第一段 686,803 个单值新 h 候选仍无一严格变短；2) 190 个等长
  frontier 的第二段 7.3M 个候选也无严格更短。不是调度/回放拒绝（没有 size win）；
  也不是预算提前用尽后有未探索 frontier（第二段 190/190 都测过）。
- 因此“先一个中性新值、再一个下降新值”的路径也不支持继续投资 new-value 局部
  改写；不再扩样、不换种子、不跑 check。

## 证据与复现

在 `competitions/santa-2026`：

```sh
python research/v29-two-value/freeze.py
python -u research/v29-two-value/run.py --phase dev
```

- 冻结：[research/v29-two-value/freeze.json](../../../research/v29-two-value/freeze.json)，
  dev `aec62535…9e56`；[dev_puzzles.csv](../../../research/v29-two-value/dev_puzzles.csv)。
- 结果：[dev-summary.json](dev-summary.json)、[dev-ledger.json](dev-ledger.json)、
  [dev-metrics.csv](dev-metrics.csv)；双回放
  `validation/{single-new,two-new}.{python,bigint}.json`。
- 输入哈希：题面 `b0c70d84…0428`，H `b6087bf0…8221`，V19 `4bd4c2ce…0621`；
  两臂输出 SHA-256 均为 `ead2dde4…6cf`（等于 baseline 输入）。
