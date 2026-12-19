# V18 P1 千题扩样：共享枢纽候选池的 1,000 题 R 对照（2026-12-20）

状态：**千题扩样完成，按冻结 B 候选池 `Σ(A−B)=+89`、1,000/1,000 双回放合法；但 B top1 单构造为 −2,554，R 总分 146,664 仍远高于当前归档 H=132,487，不能改变“目标未达成”。**

本报告是 [V18 P1 小批对照](report.md) 在用户指示“先扩大到1000题测试吧，然后去探索新的方案或优化”后的一次性扩样结果。A/B 构造器、种子、共享枢纽规则均未改动；只把每臂 CPU 上限按 180 秒/24 题等比例扩为 7,500 秒，逐题上限仍为 20 秒。没有导出后优化、没有 S/F 后处理，也没有改默认、`submissions/latest.json`、`main` 或 joint 归档。

## 结果

| 集合 / 臂 | 题数 / 合法 | 总步数 | 最长 | 胜/平/负 vs A | Σ(A−B) | CPU / 墙钟秒 | 输出 SHA-256 |
| --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| full A（单构造） | 1000/1000 | 146,753 | 307 | — | — | 750.42 / 757.62 | `7af0b18be6b5880a0f82d6deaf6afafc3b11111f502c836947d60bc350c88400` |
| **full B（冻结候选池）** | **1000/1000** | **146,664** | 307 | 333 / 337 / 330 | **+89** | 2,042.39 / 2,060.41 | `a7ccc8d8900c874cb2db2bcb758e4cf38b81a073e108b1d76c8a6edb572c475a` |

- 两份输出均通过 `src/verify.py` 与 `node research/joint-search/replay.cjs`，两边 `score / max_steps / submission_sha256 / puzzles_sha256` 一致，`validated=1000`，`puzzles_sha256=b0c70d84…500428`。没有非法、缺题、超时或失败。
- CPU 上限：两臂 7,500 CPU 秒/批、逐题 20 秒；实际 A 750.42、B 2,042.39（B 是 A 的 2.72×），单题最大 A 5.74、B 14.60 秒。按 B 自身 CPU 计，每百 CPU 秒相对 A 净省 4.36 步；两臂合计成本计 3.19 步。
- 冻结记录：`research/v18-p1/frozen-full.json` SHA-256 `da36683d5a0f6aed9fe466a3c055938dfc4c7e570d2ce69eff0347410aa10110`，扩样预注册提交 `acd871f`；父小批冻结 `623b1529…ccad`，数据 SHA 同上。单进程按官方 1,000 题顺序交替 A/B，A/B 记录共 2,000 条全部落盘；`full` 逐题台账 [full-rows.csv](full-rows.csv) 共 2,567 行（A 1,000、B 1,567），逐题指标 [full-metrics.csv](full-metrics.csv) 共 1,000 行。

## 单构造、候选池与跨臂择短

| 口径 | 1,000 题步数 | 相对 A | 说明 |
| --- | ---: | ---: | --- |
| A 单构造 | 146,753 | — | 冻结 `richraw/bands88raw/compactraw`，8 次、零 polish |
| B top1 单构造 | 149,307 | **−2,554** | 仅取 top1 共享枢纽；283 胜 / 331 平 / 386 负 |
| **B 冻结候选池（B 臂）** | **146,664** | **+89** | top1 或 top1+top2，逐题合法取短；等长保留前项 |
| A+B 再择短（诊断） | 145,865 | +888 | 需两臂成本，不用于门槛，也不等于 B 臂 |

- **B 的 +89 不是 top1 单构造的收益。** 单构造在 386 题上变长，合计多 2,554 步；候选池把 155 题切到 `top1+top2`，这些题相对候选 1 共再省 2,643 步（其中 1 题异常见下）。
- **一个极端异常主导了候选 2 的“救场”。** `scored_0218`：A=301，`hub1` 候选=2,579，`hub1+hub2` 候选=307；仅此一题候选 2 就省了 2,272 步。候选 2 在其余 154 题合计再省 371 步。`hub1+hub2` 最终仍比 A 差 6 步（307>301），所以这不是 A 的改善，只是避免了候选 1 的严重退化。
- 排除 `scored_0218` 后：B 候选池相对 A 仍 **+95**，B top1 单构造则 **−276**。即候选池的收益不全来自异常点，但单构造的稳健性仍然没有建立。
- 333 题 B 胜出，337 平、330 负；最大的 B 胜题：`scored_0996` 149→129（+20）、`scored_0802` 201→188（+13）、`scored_0920` 160→148（+12）、`scored_0848` 274→262（+12）。最大退步：`scored_0498` 125→135（−10）、`scored_0203` 211→219（−8）、`scored_0985` 132→140（−8）。

### 分层

| 分层 | n | A | B | Σ(A−B) | B 胜/平/负 | B 首候选 A−B |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| independent | 242 | 51,113 | 50,893 | **+220** | 134/37/71 | −2,231 |
| bands | 211 | 39,648 | 39,688 | **−40** | 67/55/89 | −112 |
| compact | 547 | 55,992 | 56,083 | **−91** | 132/245/170 | −211 |
| **合计** | **1000** | **146,753** | **146,664** | **+89** | **333/337/330** | **−2,554** |

收益仍集中在 independent；bands/compact 净负。independent 的 −2,231 首候选差主要也来自 `scored_0218`（−2,278）；剔除后 independent 首候选为 +47，仍不足以让单构造整体转正。样本从 48 题扩到 1,000 题后，B 候选池的净幅度从 +11/+7 变为 +89（约 0.06%），方向一致但很小；不能用它宣称千题分数已接近 131,000。

### 共享枢纽使用

- 1,000 题中 806 题至少有一个共享枢纽候选、194 题无 2–3 目标候选按原构造；`hub1` 651 题、`hub1+hub2` 155 题。
- 691 个枢纽构造实际被至少一个原目标祖先使用（均值 12.07 个目标、最多 32 个）；**115 个枢纽未被任何原目标使用**（另有 194 个无枢纽题计为复用 0）。这说明“按预测成本强制建枢纽”并不保证真实摊销，必须按合法步数验收。
- 逐题 `B_hubs`、覆盖目标组大小、实际复用数、来源和程序哈希见 [full-metrics.csv](full-metrics.csv)；候选与父链见 [full-rows.csv](full-rows.csv)。

## 与小批合并判断

- 小批 dev +11、check +7 到千题 +89，按冻结候选池口径均为正；但 single top1 在 check 已经 −3，千题更扩大到 −2,554，因此“共享枢纽单构造”没有独立过门槛。
- 全局当前最佳仍为 [H 132,487](../../submissions-best-2026-12-20.md)；本轮只是把 R 从 0 建立为 A=146,753 / B=146,664，未在 R 上做固定后处理，也没有与 F/H 混合。按 [V18 计划](../../roadmap/v18-plan.md)，下一步若继续 R 路线，应先冻结固定后处理预算再单列 S/F；若直接追求 131,000，则本轮不提供足够证据，仍需新的优化算子，不应继续只加共享枢纽候选或加 seed。
- 本轮没有修改 `src/`、默认 V12、`submissions/latest.json`、`main` 或 joint；未提交 Kaggle；官方数据没有进入 Git（Kaggle 规则禁止再分发 Competition Data）。

后续旧优化器/r22/reconnect 新 seed/cone 与配方并集探针见 [post-full-probes.md](post-full-probes.md)：在已测范围内同样没有降低 H=132,487。

## 复现与验证

从 `competitions/santa-2026/`，在已有冻结配置上运行：

```sh
python research/v18-p1/run_full.py
python src/verify.py data/puzzles.csv experiments/v18-p1/full/full-A.csv
python src/verify.py data/puzzles.csv experiments/v18-p1/full/full-B.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v18-p1/full/full-A.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v18-p1/full/full-B.csv
python research/v18-p1/analyze_full.py
```

`run_full.py` 支持断点续跑：逐题 `records.jsonl` 写入后才推进；完成时导出 `full-A.csv`、`full-B.csv`、`full-A.json`、`full-B.json`、`summary.json`。本次运行 2,000 条记录用时约 2,796 秒墙钟。验证证据复制在 [validation/](validation/)：`full-A/B.{python,bigint}.json`；机器可读汇总为 [full-summary.json](full-summary.json)。小批预注册、题单和代码在 `research/v18-p1/frozen.json`、`frozen-full.json` 及对应提交中。
