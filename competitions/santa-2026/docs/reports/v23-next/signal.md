# v23 signal：compile-length 从零选择 × 同一 v21.6 3 CPU s 在全新 100 题上的预注册复核

状态：**预注册复核未通过（NOT CONFIRMED）。**

- 预注册（`research/v23-next/signal/freeze.json`，SHA-256 `48e199d6…e53e`，时间戳
  `2026-12-23T18:05:52Z`，早于任何一条 v23 臂结果）要求 **G1–G5 全部为真才 PASS**。
- 实测：**G1 ✓**（接后 `Σ(A−B)=+11 ≥ 8`）、**G2 ✓**（B 严格胜 24 ≥ 5）、
  **G3 ✗**（去掉最大胜题后 `11−9=2 < 4`）、**G4 ✓**（四条 CSV 双回放 100/100）、
  **G5 ✗**（总 CPU 预算在区间内，但 B 在 `scored_0104` 单题日志 CPU 8.3 s 超预注册 6.0 s 上限）。
- 因此按冻结的 decision rule，**不确认 v22「裸分 B 更差、接同一优化器后 B 反超」的 +22 信号**。
  即使把 G5 的单题超时视为 v21 `--cpu` 的实现细节、只看主门槛，**G3 仍然失败**：正和完全依赖
  一题 9 步的 B 胜（`scored_0893`）。
- 裸分（次要，不参与门槛）：A=13219，B=13214，**Σ(A−B)=+5**，B 胜/负/平 = **10/8/82**。
  这与 v22 的裸分负号（dev −9、holdout −10）相反，说明裸分差本身在不同 cohort 间不稳定。

## 1. 背景与这一轮要回答的问题

v22 的 `fromzero` 实验在 dev 24 与 holdout 100 上观察到：

| 样本 | 从零 A=V19 | 从零 B=编译步数选择 | 接同一 v21.6 3 CPU s 后 A | B | 接后 A−B |
|---|---:|---:|---:|---:|---:|
| dev 24 | 3487 | 3496（裸差 −9） | 3462 | 3447 | +15 |
| holdout 100 | 12475 | 12485（裸差 −10） | 12333 | 12326 | +7 |
| 合计 124 | 15962 | 15981（裸差 −19） | 15795 | 15773 | **+22** |

来源：`docs/reports/v22-fromzero/report.md` 第 3–5 节。v22 自己声明：这是单 seed 单次结果，
`--cpu` 截止对运行噪声敏感，不是预注册门槛结论。v23 signal 的任务是在**未参与 v22 设计/确认的
全新 100 题**上，用**先冻结的门槛**做一次能不能复现的检验。

本轮只改「同批构造候选按编译后步数选择」这一件事；没有 shift-join、没有寄存器放松、没有扫种子。
唯一新 seed 为 `20261232`（v22 用 `20261228`），固定一次，不因结果更改。

## 2. Cohort：全新 100 题

- 输入 `data/puzzles.csv`（1000 题，SHA-256 `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`）。
- 候选池 = 1000 题去掉：
  1. v22 的排除表 `research/v22-roadmap/cohorts.py::collect_exclusions`：报告 345 个 id
     （SHA-256 `63ee78d7…e5e5b1` 与 v22 `cohorts.json` 的 `excluded_sha256` 一致），其中
     **315 个是真实 puzzle id**，另 30 个是文档里引用的四位数字（>1000，不在 puzzles.csv 中）；
  2. v22 的 dev 24 + holdout 100（共 124，和排除表无交集）。
- **剩余未用池 = 561**：independent 96、bands 70、compact 395。
- 选择规则（冻结前写好）：对每个 V18 层按 `SHA-256("santa-v23-signal-v1|" + id)` 升序，
  取前 independent 24 / bands 21 / compact 55（与 v22 holdout 的分层比例相同）。
  三层都够，**无缺口**（shortfall 0）。
- 产物：
  - `research/v23-next/signal/cohort.json`（sha256 `d5001264…15ef0`）
  - `research/v23-next/signal/subset_puzzles.csv`（sha256 `4c8f1a4a…0b6f6`，官方列序、按 cohort 顺序）
  - `research/v23-next/signal/subset_ids.txt`（ids sha256 `2e65229f…1f767e`）

选择完全由 hash 决定，与结果无关，且发生在任何 v23 臂运行之前。
（并发 v23 任务 `gap200` 的 top200 名单与本 cohort 有 15/100 重合，`variants` 用全 1000 题；
二者名单来自 v22 既有候选的 gap，与本轮结果无关，未参与选择或门槛；见 §8。）

## 3. 预注册（freeze）与 arms

- `research/v23-next/signal/freeze.json` 的 SHA-256：
  `48e199d68857c7a9b44284ab9138324734902e3a766611a3b25900618887e53e`
  （`freeze.sha256` 同时钉住 freeze/cohort/subset/ids 四个文件，已在运行前 `shasum -c` 验证）。
- 设计（缩写）：
  - **A_zero**：`experiments/v19-full/v19.csv` 对应该 100 题的 V19 程序（原样读取其长度）。
  - **B_zero**：`research/v22-roadmap/fromzero/chain.py::search_v19_compilechoice(row)`，
    即 v22 的两阶段编译步数选择链（同一套 compilebuild 构造器与 native 优化器，代码未改）。
  - **A_after / B_after**：对两条从零线各接同一个 v21.6 3 CPU s：
    `experiments/v21-tools/v21_triwalk_pro`，参数
    `--cpu --multi-temp --threads 1 --time 3.0 --seed 20261232`，8 shard，
    通过 v22 未改动的 `research/v22-roadmap/window_ab.py::run_v21_arm`（显式传新 seed）。
- 预注册门槛（`freeze.json → gate`，逐项定义如下）：
  - **G1**：`Σ_i (A_after_i − B_after_i) ≥ 8`
  - **G2**：`count_i [B_after_i < A_after_i] ≥ 5`（B 严格胜）
  - **G3**：`Σ_i d_i − max_i d_i ≥ 4`，`d_i = A_after_i − B_after_i`；
    去掉一题 attaining max（并列取字典序最小 id）后的和。
  - **G4**：A-zero、B-zero、A-after、B-after 四条 CSV 在 `subset_puzzles.csv` 上各 100/100
    通过 `python3 src/verify.py` 与 `node research/joint-search/replay.cjs`，两份回执共享字段一致，
    Python score 等于 CSV 程序长度之和。
  - **G5**：两臂 after 的 seed/预算/8 shard/精确 flags；100 条逐题日志；8 个 shard summary 的 n
    合计 100；`seen==100`；实测 child CPU 各在 `[290, 330]` s；逐题日志 CPU 各 `≤ 6.0 s`；
    日志合计与实测差 `≤ 2%`；优化器输出不得长于输入。
  - 决策：**G1–G5 全真 = PASS，否则 NOT CONFIRMED**；不改阈值、不换 seed、不重跑同一 cohort。
- 次要指标（不参与门槛）：裸分 `Σ(A_zero − B_zero)`、裸分胜平负、逐层拆分。

## 4. 结果

### 4.1 裸分（次要指标）

| 层 | n | A_zero (V19) | B_zero | A_zero−B_zero | B 胜/负/平 |
|---|---:|---:|---:|---:|---:|
| independent | 24 | 4427 | 4419 | +8 | 8 / 4 / 12 |
| bands | 21 | 3682 | 3683 | −1 | 2 / 2 / 17 |
| compact | 55 | 5110 | 5112 | −2 | 0 / 2 / 53 |
| **合计** | **100** | **13219** | **13214** | **+5** | **10 / 8 / 82** |

- 裸分 `Σ(A_zero − B_zero)=+5`：B 比 V19 **短 5 步**（B 严格胜 10、负 8、平 82）。
- v22 的期望方向是负（dev −9、holdout −10）；在全新 cohort 上是 **+5**，方向相反。
  裸分差不是本轮门槛，只作描述；它说明「B 裸分更差」并不是稳定结论。
- 逐层：independent 上 B 明显更短（+8），bands、compact 基本持平（−1、−2）。

### 4.2 接同一 v21.6 3 CPU s 之后（预注册主指标）

| 层 | n | A_after | B_after | A_after−B_after | B 胜/负/平 | A 被优化步数 | B 被优化步数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| independent | 24 | 4409 | 4402 | +7 | 10 / 8 / 6 | 18 | 17 |
| bands | 21 | 3654 | 3657 | −3 | 6 / 10 / 5 | 28 | 26 |
| compact | 55 | 5041 | 5034 | +7 | 8 / 10 / 37 | 69 | 78 |
| **合计** | **100** | **13104** | **13093** | **+11** | **24 / 28 / 48** | **115** | **121** |

- A_after=13104（从 13219 省 115 步），B_after=13093（从 13214 省 121 步），
  **`Σ(A_after−B_after)=+11`**。
- **B 严格胜 24、负 28、平 48**。正差合计 57、负差合计 −46（+57−46=+11）。
- 最大 B 胜题：`scored_0893`（compact，A_zero=B_zero=132；A_after=132，B_after=123，**+9**）。
- **去掉这一题后 `Σ=2`**（11−9），即 G3 的 `≥4` 不成立。
- 其他较大的 B 胜：`scored_0239` +7、`scored_0411` +4、`scored_0829`/`scored_0704`/`scored_0606` 各 +3；
  较大的 B 负：`scored_0112` −5、`scored_0004`/`scored_0291`/`scored_0803`/`scored_0968` 各 −3。
- v21 对两臂的改进题数：A 58 题、B 54 题；两臂都改进 43 题、仅 A 15 题、仅 B 11 题。

### 4.3 预注册门槛逐项判定

| 条件 | 定义 | 实测 | 阈值 | 结果 |
|---|---|---:|---:|---|
| G1 | `Σ(A_after−B_after)` | **+11** | ≥ 8 | **✓** |
| G2 | B 严格胜题数 | **24** | ≥ 5 | **✓** |
| G3 | 去掉最大胜题后的和 | **2**（11−9） | ≥ 4 | **✗** |
| G4 | 四条 CSV 双回放 100/100 | all ok | true | **✓** |
| G5 | 总 CPU 区间等 + 逐题 ≤6.0 s | 总预算 ✓；B 单题 8.3 s | true | **✗** |

- G5 的细节：两臂实测 child CPU 为 A=300.821 s、B=305.636 s，都在 `[290,330]`；
  日志合计 300.5 / 305.4 s（相对差 0.107% / 0.077%）；8 shard、100 条日志、summary n=100、seen=100、
  flags/seed 均符合。唯一不符合的是**预注册的逐题上限**：B 的 `scored_0104` 日志显示
  `scT=8.0 /8.3s`（该题 B 240→240，d=0，未改优；总预算仍为 305.636 s）。
  `--cpu` 的 3 s 是软截止（v22 也见过 4.4 s 的溢出），本轮 B 出现一次 8.3 s。按 freeze 原文 G5=✗。
- **最终判定：NOT CONFIRMED。** G3 失败已足够；即使把 G5 的单题溢出解释为 v21 实现细节、
  认为主门槛 G1–G3 才是实质，G3 仍失败，结论不变。
- 解释：本轮在「总和」这一项上复现了正方向（+11，达到 ≥8），B 严格胜数也充足（24）；
  但正差不稳：B 的负题 28 多于胜题 24，+11 中的 9 步来自同一题；去掉它后只剩 +2。
  与 v22 的 +22（最大胜题贡献多少未预注册）相比，这一轮没有通过「去掉最大胜题」的稳健性门槛。

## 5. 合法性与双回放

四条 CSV 都在 `research/v23-next/signal/subset_puzzles.csv` 上由两个独立验证器验证：

| CSV | score | max_steps | Python verified | BigInt verified | 两份一致 | CSV sha256 |
|---|---:|---:|---:|---:|---|---|
| `input-A.csv`（A-zero） | 13219 | 273 | 100/100 | 100/100 | ✓ | `eb938faf…a974abe` |
| `B-zero.csv`（B-zero） | 13214 | 273 | 100/100 | 100/100 | ✓ | `6c131340…a3a6982` |
| `after-A.csv` | 13104 | 273 | 100/100 | 100/100 | ✓ | `0992e9dc…a3217f4` |
| `after-B.csv` | 13093 | 273 | 100/100 | 100/100 | ✓ | `f38d81ed…778ed3` |

- 回执：`research/v23-next/signal/receipts/{A-zero,B-zero,A-after,B-after}.{python,bigint}.json`；
  汇总 `research/v23-next/signal/validation.json`（`all_ok=true`）。`puzzles_sha256` 均为 subset 的
  `4c8f1a4a…`；每份 Python score 与 CSV 程序长度之和一致（由 `validate.py` 校验）。
- 命令（逐条等价）：
  ```sh
  python3 src/verify.py research/v23-next/signal/subset_puzzles.csv experiments/v23-next/signal/after-A.csv
  node research/joint-search/replay.cjs research/v23-next/signal/subset_puzzles.csv experiments/v23-next/signal/after-A.csv
  ```
  其他三条同理；`validate.py` 一次跑完 4×2 回并写回执。

## 6. CPU、seed 与运行

- **after 阶段（预注册主实验）**：v21.6，`--cpu --multi-temp --threads 1 --time 3.0 --seed 20261232`，
  每臂 8 shard、100 题。
  - A：实测 child CPU **300.821 s**（8 shard 并发，墙钟 87.3 s）；逐题日志 3.0 s 起，最大 3.5 s（`scored_0403`）。
  - B：实测 child CPU **305.636 s**（墙钟 94.5 s）；逐题日志 3.0 s 起，最大 **8.3 s**（`scored_0104`）。
  - 两臂合计 606.457 child CPU 秒；`--cpu` 预算 nominal 为 100×3=300 s/臂。
  - 8 个 shard 的 `[V21_TRIWALK_PRO SUMMARY]` 的 n 合计 100；`after_run.json` 的 `seen=100`；
    100 条逐题日志 id 与 cohort 完全一致；日志合计与 `resource.RUSAGE_CHILDREN` 实测差 <0.2%。
  - 运行时间：2026-12-23T18:55:59Z → 18:59:01Z（`experiments/v23-next/signal/after_run.json`）。
- **B-from-zero**：`chain.py::search_v19_compilechoice`，100/100 完成，0 error；100 题
  逐题 worker 墙钟合计 7965.1 s（不含暂停；含机器拥挤时的等待），单题最大 584.34 s
  （`scored_0655`）。
  - 实际执行被 lead 要求暂停一次：18:06:01Z 起用 8 worker 跑到 20/100；18:16Z kill 保留
    `B-zero.json.partial.jsonl`；18:39:34Z 起用 4 worker 续跑剩余 80 题，18:55:54Z 完成
    （续跑段墙钟 979.5 s）。worker 数只影响墙钟，不影响逐题结果。
  - 触发暂停的原因是整机 loadavg 一度 ~268（10 核）；诊断发现 host 10 核 100% busy 但可读
    进程 CPU 合计仅 0.2–0.3 核（大量 kernel 线程不可读、memory pressure level 2、swap
    3.48/4.0 GB）。这与实验设计无关，但显著拉长了墙钟。
- B-from-zero 的**总 CPU 没有用 rusage 单独计量**（v22 的 `run.py` 也没有）；这里只报告
  墙钟/worker 时间，避免把墙钟当 CPU。这是本报告 CPU 口径的一个限制。

## 7. 逐题 ledger 与来源

- `research/v23-next/signal/ledger.csv`（100 行，按 cohort 顺序）。列：
  `id, stratum, A_zero, B_zero, A_minus_B_zero, A_after, B_after, A_minus_B_after, A_saved,
  B_saved, bare_winner, after_winner, A_cpu_reported, B_cpu_reported, source_A, source_B,
  source_after`。
- 来源：
  - A：`experiments/v19-full/v19.csv`（V19 冻结输出，1000 题 137,031；文件 sha256
    `4bd4c2ce…b0621`）的子集。
  - B：`research/v22-roadmap/fromzero/chain.py::search_v19_compilechoice`
    （sha256 `25b9aa35…a5d73`）＋ 同一套 compilebuild 构造器（bands/cold/ladder/latent/refine）
    与 `experiments/native-current/{walk,split,cascade}`；本轮的驱动为
    `research/v23-next/signal/run_b.py`。
  - after：`experiments/v21-tools/v21_triwalk_pro`（sha256 `46c0cb14…28aa1`）＋
    `research/v22-roadmap/window_ab.py::run_v21_arm`（sha256 `ba0e5ce1…803f6`，未改）。
  - 逐题 v21 日志 CPU 时间在 ledger 的 `A_cpu_reported` / `B_cpu_reported`。
- 关键细节：`scored_0893` 是最大 B 胜（+9），`scored_0104` 是 B 的 8.3 s CPU 溢出题（d=0）；
  完整 100 行见 ledger。

## 8. 解释、限制与偏差

1. **预注册判定是 NOT CONFIRMED**：不确认 v22 的「接同一优化器后 B 领先」信号。
   G1/G2 通过只说明「方向存在」，G3 失败说明它不够稳健；G5 另有一项单题 CPU 超限。
2. **脆弱性**：+11 依赖 `scored_0893` 这一题（+9）；B 胜 24 少于 B 负 28，正和 57 对负和 −46。
   若把 `--cpu` 的 3 s 视为噪声边界，胜负题会翻转；v22 报告已提示 `--cpu` 截止对运行噪声敏感。
   本轮只跑了一个 seed、一次预算、一个 cohort，没有 seed/budget 扫描，不能给出显著性或方差估计。
3. **裸分方向翻转**：v22 裸分 B 略差（−9/−10），本轮 B 裸分反超 +5。说明「B 的构造略差」也
   不是稳定事实；两个 cohort 的差异（或随机性）值得注意。
4. **G5 的技术性**：`--cpu` 是软截止，B 在 `scored_0104` 跑了 8.3 s（`scT=8.0`），
   超出我们预注册的逐题 6.0 s 上限；总预算 305.636 s 仍在 `[290,330]` 内。该题 d=0（未改优），
   不直接给 B 加分；但按 freeze 原文 G5=✗。即使忽略 G5，G3 仍使判定为 NOT CONFIRMED。
5. **运行偏差（如实记录，见 `post_freeze_notes.json`）**：
   - freeze 写 B-zero「8 processes」；实际前 20 题用 8 worker，因 lead 负载协调暂停后用
     4 worker 续跑 80 题（逐题结果与 worker 数无关；checkpoint 只复用已完成记录，0 error）。
   - `analyze.py` 第一次运行因一行断言写错（`assert list(v19) >= ids`，list 字典序比较）中止，
     改为 `assert set(ids) <= set(v19)` 后正常出结果；只影响分析脚本，不改 cohort/arms/阈值/数据。
     freeze 中 `analyze.py` 的哈希（`898e9874…`）是修改前版本，现哈希 `248cfe12…`。
6. **并发任务重合**：本轮 cohort 与并发 `gap200` 的 top200 有 15/100 交集（如 `scored_0004`、
   `scored_0856` 等），`variants` 使用全 1000 题；它们的名单/结果未参与本轮的 cohort 选择、
   freeze 或门槛（本 cohort 在 v23 任何结果前已由 hash 冻结）。
7. **只是诊断，不是候选**：从零两臂接 3 s 后约 13,093–13,104，远高于当前 131,503 候选；
   没有并入任何提交/成绩指针，未改 `src/`、`main`、默认版本、`submissions/latest.json`，
   未 commit、未 push，也不打算因本次结果改动。
8. **可复现性**：freeze 与 cohort 的 sha256 已钉住（`freeze.sha256`），实验代码/二进制哈希在
   `freeze.json` 的 `artifact_hashes`/`code_hashes`；v21 卡在 v22 冻结的设置（`--multi-temp`、
   1 thread、`--cpu` 3 s）只换了新 seed。B-zero 的 `seconds` 是墙钟，受机器负载影响，不可当作 CPU。

## 9. 复现

```sh
cd competitions/santa-2026
# 冻结产物已存在；手工重跑 build_cohort.py / freeze_prereg.py 会刷新时间戳与哈希。
python3 research/v23-next/signal/build_cohort.py
python3 research/v23-next/signal/freeze_prereg.py
python3 research/v23-next/signal/run_b.py --jobs 8 \
  --out experiments/v23-next/signal/B-zero.json --csv experiments/v23-next/signal/B-zero.csv
python3 research/v23-next/signal/run_after.py --jobs 8
python3 research/v23-next/signal/validate.py
python3 research/v23-next/signal/analyze.py
```

- `run_b.py` 可恢复：已完成题目追加在 `<out>.partial.jsonl`，重跑只补缺题。
- B 的构造依赖 v22 的 `compilebuild` 二进制；本报告未重建它们（沿用 v22 冻结产物，哈希见
  `freeze.json → artifact_hashes`）。这是「同一套 v22 代码/二进制」的复现，不是重新编译的独立复现。
- 主要文件：`research/v23-next/signal/{cohort.json,freeze.json,freeze.sha256,ledger.csv,
  summary.json,gate.json,validation.json,receipts/,post_freeze_notes.json}`；
  原始 CSV / 日志 / B 输出在 `experiments/v23-next/signal/`。

## 10. 附：哈希速查

- `freeze.json` = `48e199d68857c7a9b44284ab9138324734902e3a766611a3b25900618887e53e`
- `cohort.json` = `d5001264180362c1b7b684dabcc554e036f6f99724038e23e51379ebe9615ef0`
- `subset_puzzles.csv` = `4c8f1a4aed27791a3b68663115fd41a08cfeb79622bf902f6b4099c090e0b6f6`
- ids sha256 = `2e65229f7fba5f99cd6880ed07f75a3f342cfaa9c9e2bcffc67d1db5e41f767e`
- `ledger.csv` = `a6b9730cc688bec3c0e73e7b0139af4aa5e120f74a23bf9ea41c780ace9db710`
- v19.csv = `4bd4c2cec21b7a03b276fe757d383d88cd73efa8925c663eb0fc4c87d52b0621`
- v21 二进制 = `46c0cb147670064f62f0c7601d37cb3aa34d12fbcc54f2517e6922c558828aa1`
- chain.py = `25b9aa35f1c30ce5649dd79dae5795762e95a806b5c6951612577466457a5d73`
- before/after CSV sha256 见 §5 表与 `validation.json`；`after_run.json` 记录 CPU 与 flags。
