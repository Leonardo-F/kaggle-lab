# v22 roadmap 总览：从零选构造 / 跨目标窗口重写 / 同预算算力分配

2026-12-23，`research/santa-roadmap`。所有结果是本地步数（越低越好），**没有提交
Kaggle，没有改 main / 默认版本 / `submissions/latest.json` / 正式成绩指针**。

## 0. 输入与口径（两个空）

- 官方题面：**`competitions/santa-2026/data/puzzles.csv`**，SHA-256
  `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`（1,000 题）。
- 本地 131,535 研究候选：**`competitions/santa-2026/experiments/merged-best-131535.csv`**，
  SHA-256 `a220e2fd078045580e020459d42951a86d98fc9dd1ff1239d09e3c4ff782e4e2`，
  1,000/1,000 Python+BigInt 双回放，最长 290（`docs/reports/merged-131535/summary.json`）。
  本轮**优化器和预算调度都以它为基线**，没有与仓库 `submissions/latest.json` 指向的
  131,590 混算，也没有改 `submissions/`。
- 从零对照：已认证的 V19 `--version v19` 全千题输出
  `experiments/v19-full/v19.csv`（137,031，SHA-256 `4bd4c2ce…b0621`）。
- 冻结 cohort（`research/v22-roadmap/cohorts.json`）：**dev 24**（independent / bands /
  compact 各 8）与 **holdout 100**（24 / 21 / 55），按固定 hash 排序、分层取；排除了
  旧六批、P1、等长、cone-count、joint-pair、mixed-bridge、shift-join、v21-regpressure
  及文档中单看过的 ID。dev 用于设计/确认，holdout 未参与设计；两者都曾出现在历史
  日志里，不是「未见题」，不能作泛化声明。
- 没有重复 shift-join、寄存器放松或扫种子；每项只用单一 seed 20261228。之前所有
  负结果（等长分解、cone-count、joint-pair、mixed-bridge、shift-join、regpressure）
  仍然成立，本页只记本轮新东西。

## 1. 结论表（同 CPU 预算的逐题 A/B）

| 线 | A（对照） | B（新） | 样本 | Σ(A−B) | 结论 |
|---|---|---|---|---:|---|
| ① 从零 · 裸分 | V19 | 按编译步数两阶段选构造 | 124 | **−19** | 无收益（B 略差） |
| ① 从零 · 接同一 v21 3 s | V19→v21 | B→v21 | 124 | **+22** | 仅方向性信号（非预注册） |
| ② 优化器 · 小窗口重写 | v21.6 3 s | 窗口重写 3 s | 124 | **0** | 无收益（0 次接受） |
| ③ 预算调度（同算子同总预算） | uniform 3 s | 探针 + top-25% 加时 | 124 | **−1** | 无收益 |
| 融合（所有合法候选逐题取短） | 131,535 | 131,532 | 1,000 | —（省 3 步） | 3 题各 −1（研究候选） |

- ① 裸分 dev −9、holdout −10；接同一 v21 后 dev +15、holdout +7。**两者方向相反**：
  从零排序本身变差，但接同一优化器后 B 反超。后者没有预注册门槛、单 seed 单次，
  且 v21 的 `--cpu` 到点截止有 0↔1 步的跨运行波动（③ 的 uniform 3 s 在 `scored_0483`
  是 166，② 同 seed 同预算的 A 臂这次是 167），只能当待复核信号。
- ② 的 B 在 dev 24 上 190 个窗口、holdout 100 上 865 个窗口，0 次接受；设计阶段的
  全窗口预扫描（1,896 窗口 × 4 算子，7,584 次调用）也是 0。见 [② 报告](../v22-window/report.md)。
- ③ 的 dev H=A=B=3327（0 改善）；holdout H=11958、A=11957、B=11958，唯一差异
  `scored_0483`（uniform 省了 1 步）。CPU 实测 B/A=1.0003（±2% 内）。见
  [③ 报告](../v22-scheduling/report.md)。
- 融合得到的研究候选 **131,532**（相对 131,535 省 3 步），来自 3 个不同题的合法
  单步改善，逐题来源见 `docs/reports/v22-roadmap/sources.csv`；千题
  Python `src/verify.py` 与 BigInt 回放均 1,000/1,000，SHA-256
  `58bd83c5667bb94bfe2ed7ce389e3411cb40d4af73f1a1dfc631a940347f24ef`，最长 290。
  **不改 latest.json，不称为机制通过**——这是把失败门槛实验里的合法单题结果逐题取短。

## 2. ① 从零：按编译后步数选构造

实现与逐题表在 [① 报告](../v22-fromzero/report.md)、`research/v22-roadmap/fromzero/`、
`docs/reports/v22-fromzero/{ledger.csv,diagnose-dev.json}`。

- 证据：在 dev 24 的 V18 raw 阶段 5,406 个 `solve` 调用里，**222 个（4.1%）** 有
  「节点数更小、旧 price 不高于旧胜者 price」的候选（局部上界 234 步）。真实案例：
  `scored_0633` call 72 旧胜者 6 → 5，call 78 6 → 5，call 90 7 → 6 等。
- 原型：Stage 1 用旧 price/剪枝/随机数不动，旁存同 size 最低价候选；Stage 2 只在
  price ≤ 旧胜者的候选中取节点数最小者（并列留旧）；`Builder.run` 与 `Orchard.run`
  各接一处，其余 9 阶段原样。影子构建在 `fromzero/compilebuild/`。
- dev 24：A 3,487 → B 3,496（A−B **−9**，1 胜 6 负 17 平）；holdout 100：
  A 12,475 → B 12,485（A−B **−10**，11 胜 10 负 79 平）。全部双回放通过。
- 接同一 v21.6 3 CPU s/题（seed 20261228）：dev A 3,462 / B 3,447（+15）；
  holdout A 12,333 / B 12,326（+7）；合计 **+22**（41 胜 28 负 55 平），四条 CSV
  双回放通过。仍远高于 131,535 基线。

## 3. ② 优化器：跨相邻目标的小窗口联合重写

- 窗口 = 值图首次定义顺序的连续切片（长 8/6/4，以目标结尾）；入口 B = 切片外操作数，
  出口 O = 切片内目标或被窗外读的值。窗内把 mini 题交给现有 `refine/walk/split/cascade`
  做有界搜索；更短 mini 程序嵌回 → 整题重 `schedule` + `replay` → 只收严格更短。
  窗外定义冻结，寄存器由既有无溢出调度器在 48 槽内重排。
- dev 24：A（v21 3s）= B（窗口 3s）= 3,327 = 基线，24 平；holdout 100：
  A = B = 11,958 = 基线，100 平。窗口尝试数 190 / 865，接受 0；两臂 124/124 双回放。
- 设计前预扫描已 0 命中（dev 全窗口 7,584 次算子调用、48 个窗口 v21 mini、排除题
  180 窗口×4 算子 + 30 窗口 v21 mini）。见 [② 报告](../v22-window/report.md)。

## 4. ③ 分配算力：同总预算的题级调度

规则只用历史 v21 逐题日志（10 s pass 作短探针代理）：前次有 gain 的题下次再 gain
39/244=16.0%，无 gain 5.6%；零 gain 时 diversity=4 为 6.1%、<4 为 3.1%。排序键
`(-probe_gain, -diversity, -capped_sum_g, sha256(id))`，取前 K=N/4 题。预算
dev 24×3 s=72 s：B=24×1 s 探针 + 6×8 s top-up；holdout 100×3=300 s：B=100×1 +
25×8。同一 v21.6 `--cpu --multi-temp --threads 1`、seed 20261228、**不换算子**，
所以差异只能是预算调度。见 [③ 报告](../v22-scheduling/report.md) 与
`research/v22-roadmap/scheduling/freeze.json`（SHA-256 `048e52…f8a0`）。
—— 「哪个现有算子」这一问，本轮冻结选择是固定 v21.6（探针的算子 g 计数只进
diversity 排序，不切换配置），这样才是纯预算调度收益而非算法收益。

## 5. 融合：逐题来源与双回放

`research/v22-roadmap/merge_round.py` 把 baseline 与 12 个上表的合法候选 CSV 逐题
严格取短（等长保留先源），得 `experiments/v22-roadmap/merged-v22-best.csv` = **131,532**：

| 题 | 131,535 → 131,532 | 来源 |
|---|---:|---|
| `scored_0275` | 146 → 145 | ① B→v21 holdout |
| `scored_0483` | 167 → 166 | ③ uniform 3 s holdout |
| `scored_0730` | 105 → 104 | ① A→v21 holdout |

- 全千题 `src/verify.py`：1,000/1,000，score 131,532，最长 290，SHA-256
  `58bd83c5…f24ef`；BigInt 回放逐字段一致（simulator sha `af0229…ad08`）。
- 逐题 `saved / source` 在 `docs/reports/v22-roadmap/sources.csv`（1,000 行，其余 997
  行 source = baseline-131535）；机器汇总 `merge-summary.json`。
- 该候选**没有**写 `submissions/`、没有改 `latest.json`，只是研究候选。
- 这里「融合」的 3 步全部来自 holdout；dev 没有产生任何能优于 131,535 的题。

## 6. 口径与限制

- 所有「同 CPU 预算」比较都是预先用同一 v21.6 二进制、同一 seed、同一 COHORT 配置
  的 A/B；次数量级为 3 CPU 秒/题（①的从零阶段例外：A/B 都是同一批 attempts/seed，
  B 多做了候选调度/回放，见 `cpu-measure.json`）。没有为跑赢调整阈值/参数。
- **没有做 1000 题全量扩样**：①②只用 dev 24 + holdout 100。放大的千题结论不能由
  本样本推出。
- v21.6 的 `--cpu` 是时钟截止，单次同一 seed 的逐题产出会波动（见第 1 节注释）；
  一轮 A/B 不能区分小效应与噪声，本轮没有重跑或扫 seed。
- 所有报告的实验都是研究代码（`research/v22-roadmap/`），没有改动 `src/` 的生产
  求解器、默认版本或 web/报告构建输入。
- 本轮修过一个研究脚本 bug（`common.replay(row,p)` 与 `cone_graph.replay(q,p)` 的
  签名混用，曾把 v21 改进吞掉），修后原样重跑；旧结果未用，两处都在 ①② 报告里
  有「运行更正」记录。

## 7. 文件索引

- `research/v22-roadmap/cohorts.py`、`cohorts.json`、`{dev,holdout}_puzzles.csv`
- `research/v22-roadmap/fromzero/`：`scoredump.hpp`/`scorebuild.py`（诊断）、
  `compilebuild.py`（两阶段影子）、`chain.py`、`run.py`、`after_optimizer.py`、
  `diagnose.py`、`measure_cpu.py`
- `research/v22-roadmap/window_rewrite.py`、`window_scan.py`、`window_ab.py`
- `research/v22-roadmap/scheduling/`（③ 的 freeze、历史证据、run.py）
- `research/v22-roadmap/merge_round.py`
- 逐线报告：[①](../v22-fromzero/report.md)、[②](../v22-window/report.md)、
  [③](../v22-scheduling/report.md)
- 逐题：`docs/reports/v22-fromzero/ledger.csv`、`docs/reports/v22-window/ledger.csv`、
  `docs/reports/v22-scheduling/ledger.csv`、`docs/reports/v22-roadmap/sources.csv`
- 本地（git-ignored）：`experiments/v22-roadmap/{fromzero,window,dev,holdout}/`、
  `experiments/v22-roadmap/merged-v22-best.csv`


## 8. 追加：全实验归档扫描找回 24 题 −29 步 → **131,503**

在三条线收尾之后，对仓库内 **782 个 CSV（499 个含 id,program）** 做了一次只读归档
扫描（`research/v22-roadmap/archive_sweep.py` 重写为从上一步 131,532 出发）：发现
两个早先 v17-f 的中间文件里有 **24 题**的程序严格短于 131,532，合计 **−29 步**：
`experiments/v18-src/v17f/best-plus-r27-v21-10s-fused.csv`（17 题）、
`h-fused-r11-reconn604753.csv`（6 题）、`h-fused-r09-reconn604753-dev.csv`（1 题）
（全部 24 条见
`archive-sweep-sources.csv`）。这两份自身是合法 1,000 题文件（都通过 replay），
只是旧融合链没有把它们逐题并入。它们是我们自己的历史自产结果，不含公开程序。

逐题取短后得到 **131,503**（最长 290，SHA-256
`4f26d15472938ba191d9becbc1358301de21dcf990c0e70e4dd0ae9c918e7a0a`），
`src/verify.py` 与 BigInt 回放均 1,000/1,000（`archive-sweep.python.json` /
`archive-sweep.bigint.json`）。仍是研究候选，不改 `submissions/latest.json`。

**这一步的教训**：多次「逐题取短」链条会漏掉中间文件；以后每个新候选落盘后，
应该把它和**全部归档 CSV** 做一次扫描取短（成本极低，收益可达 20+ 步）。
