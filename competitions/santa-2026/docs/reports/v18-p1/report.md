# V18 P1：共享中间量的跨目标分解对照（2026-12-20）

状态：**按预注册 B 候选池双批过门槛，列为扩样候选；未跑 1,000 题、未启动 P2/P3、未改默认/latest.json/main/joint。**

> **后续扩样：** 2026-12-20 按用户指示已运行 1,000 题，A=146,753 → B=146,664（`Σ(A−B)=+89`，333/337/330），1,000/1,000 双回放合法；B top1 单构造为 −2,554，仍不能改变 H=132,487 的全局最佳。详见 [千题扩样报告](full-report.md)。本页保留小批预注册时的记录与限定。

本轮只做 [V18 P1](../roadmap/v18-plan.md#p1首先做共同选择跨目标分解)：在相同原始构造器、种子、尝试数和总 CPU 上限下，比较逐目标构造与显式选择 2–3 个目标共享中间量的分解。题面只读官方 `data/puzzles.csv`；没有内外 walk/polish、历史答案、V14/Astra，也没有导出后改写。所有成绩都是合法调度后的程序步数，未把图节点数当成绩。

## 结论

- **冻结 B 臂（候选上限 2：top1 枢纽、top1+top2 枢纽，逐题择短）双批过门槛。** E1-dev 24 题 `A=3,953 → B=3,942`，`Σ(A−B)=+11`，严格胜/平/负 **9/11/4**；E1-check 24 题 `A=4,085 → B=4,078`，`Σ(A−B)=+7`，严格胜/平/负 **12/1/11**。两批均 24/24 合法，Python 与 BigInt 回放一致，无缺题、非法、超时或失败。
- **收益不是稳健的单构造证据。** B 仅用 top1 枢纽的单构造在 dev 为 3,943（相对 A +10，8/12/4），在 check 为 4,088（相对 A **−3**，10/1/13），复核批单构造门槛不合格。check 的 +7 来自候选池：top1+top2 在 3 题被选中，合计相对 top1 单构造再省 10 步（dev 仅 1 题、再省 1 步）。因此结论只适用于预注册的候选池口径；不得把通过说成“单个共享枢纽稳定胜出”。
- **分层结果不均衡。** dev：independent +9、bands +6、compact **−4**；check：independent +12、bands 0、compact **−5**。收益集中在 independent/bands，compact 两批均退步。
- **成本更高，且已单独计费。** B 每批实际 CPU 70.34 s（dev）/82.10 s（check），A 为 24.98 / 33.19 s；两臂都低于 180 CPU 秒上限，逐题最高 11.16 s 低于 20 s 上限。按 B 自身 CPU 计，每百 CPU 秒净省 15.64 / 8.53 步；结合两臂成本计为 11.54 / 6.07 步。B 的 CPU 包含 Bloom 共享枢纽提议与候选池内全部构造。
- **只到“扩样候选”。** 未按小批外推千题，也未做 1,000 题双回放或固定后处理 S/F。扩样、处理 compact 负结果或改机制都需要用户另行确认并重新预注册。

## 开始前冻结

| 项目 | 本轮记录 |
| --- | --- |
| 编号与状态 | V18 P1；双批按冻结 B 候选池过门槛 / 扩样候选；未采用、未全量 |
| 目标和可否定判断 | 同预算、只读题面下，显式按共同依赖成本选 2–3 个目标的共享中间量，能否在合法调度后降低真实程序步数？dev 或 check 任一门槛不过即停止。 |
| 路线和阶段 | **R 纯构造**，从空目录只读题面；禁用内外 walk/polish、导出后改写和历史/融合父程序；合法调度与回放单独验证。 |
| 代码与环境 | 预注册提交 `52c0752cf83d3a522aa7c8dd3d964be3ff71ee2a`；`research/v18-p1/frozen.json` SHA-256 `623b1529639f64c6f86ceb9eea58f112ac93d9fd88495430aa490d40bc08ccad`；macOS 27.2.1 arm64、10 核、Python 3.13.2、Apple Clang 21.0.0、`-O3 -std=c++17`、单进程顺序运行。 |
| 题面和分组 | `data/puzzles.csv` SHA-256 `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`；dev CSV `7db119c0…ff3f`（ids `05bba5c6…c787`），check CSV `d5d0f97c…f9b0`（ids `10d1b9b6…79a`）；每组 8/8/8，各 24 题、互斥。 |
| 题单来源 | 按原路线图的 `santa131-v1\|<id>` 排序及 8/8/8 分层，取每层第 48–55 位为 dev、第 56–63 位为 check。原六份小批题单占第 0–47 位，V17 R03 已观察过第 0–7 位（原 E1-dev），故用同规则不重叠的新位置并冻结哈希。**不是未知官方测试集**；官方题面只含 1,000 题。 |
| 父输入清单 | **无**。所有行 `input_refs=puzzle`，两臂均从题目生成；无历史 CSV、无融合、无 V14/Astra。 |
| A | E1 原始分组构造：independent→`refine` seed 84974 `8 16 1 0 0.69 31 48`；bands→`bands` seed 524944 `8 12 1 0 0.65 31 38`；compact→`ladder` seed 710549 `8 13 1 0 0.52 31`。均为 8 次、`params[3]=0` 关闭 polish，`--jobs 1`。 |
| B | 仅改变分解选择机制：先运行冻结 `bloom 6 3 2 1909` 的 `global_basis` 候选排名（只读其 stderr 候选顺序，不使用 bloom 生成的图）；按冻结共同依赖成本筛出覆盖 **2 或 3 个目标**的共享枢纽。候选上限 2：`[top1]` 与 `[top1,top2]`；把枢纽追加为额外必算目标，再用与同层 A 完全相同的构造器/种子/8 次/零 polish；逐题取合法且更短者，等长保留较早配置；无候选时按原构造器运行。 |
| 固定随机性与开销 | 子种子沿用 `run.py`：`(全局 seed + int(sha256(json.dumps(id))[:8],16)) & 0xffffffff`；Bloom 固定 seed 1909。每题 CPU 上限 20 s、每臂每批 180 CPU 秒；A/B 按 24 题顺序单进程交替（偶数题 A→B，奇数题 B→A）；墙钟调用超时 25 s、Bloom 提议 20 s。 |
| 停止条件 | dev：`Σ(A−B)≥6`、严格胜 ≥3、24/24 合法、无缺题/超时；只过 dev 才解封 check；相同门槛再过才提出扩样。不得调 check，不得按小批外推总分。 |
| 复现入口 | 见下节命令；冻结清单 `research/v18-p1/frozen.json`，脚本 `research/v18-p1/{cohorts,shared_hub,run_batch,freeze}.py`，逐题表 `docs/reports/v18-p1/rows.csv`、`metrics.csv`，汇总 `summary.json`，回放 `validation/`。 |

## 结果与成本

dev 的 `A`/`B` 输出 SHA-256 分别为 `0a6cd9a8…1cf68` / `c878850c…98bee`；check 为 `dd871726…feb1c` / `4b9160b7…3a5`。每份均通过 `src/verify.py` 和 `research/joint-search/replay.cjs`：Python 与 BigInt 的 `score`、`max_steps`、`submission_sha256`、`puzzles_sha256` 完全一致；逐题明细见 `validation/`。

| 集合 / 臂 | 题数 / 合法 | 总步数 | 最长 | 胜/平/负 vs A | Σ(A−B) | CPU / 墙钟秒 | 输出 SHA-256 |
| --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| dev A（单构造） | 24/24 | 3,953 | 265 | — | — | 24.977 / 25.351 | `0a6cd9a87b925ee79f427c04ac2fa467688ef04f5a201ef6eac2384ba771cf68` |
| dev B（候选池 2） | 24/24 | 3,942 | 264 | 9 / 11 / 4 | **+11** | 70.335 / 71.728 | `c878850cf1c5ce0f6a806bb9c65327c88d5b24bdbe41d98c58aa6e980c798bee` |
| check A（单构造） | 24/24 | 4,085 | 280 | — | — | 33.191 / 34.061 | `dd871726d6ec1ce5e79fa599743d5792ef154b06556aa439f2229c2d9b8feb1c` |
| check B（候选池 2） | 24/24 | 4,078 | 277 | 12 / 1 / 11 | **+7** | 82.101 / 84.001 | `4b9160b7136196f522abee25f2b135c3435ca8d2509f46f30be75d03740d33a5` |

逐题 CPU 最大值：dev A 3.785 s、B 9.600 s；check A 3.867 s、B 11.157 s。两批、两臂均无 timeout、非法或失败。B 的 CPU 比 A 高约 2.8×（dev）/2.5×（check），在相同 180 CPU 秒上限内，但不是等实耗。

### 单构造、B 候选池与跨臂择短

| 集合 | A 单构造 | B top1 单构造（相对 A） | **B 冻结候选池** | A+B 再择短（诊断） |
| --- | ---: | ---: | ---: | ---: |
| dev | 3,953 | 3,943（+10；8/12/4） | **3,942（+11）** | 3,932（+21） |
| check | 4,085 | 4,088（**−3**；10/1/13） | **4,078（+7）** | 4,055（+30） |

- “B top1 单构造”只用 `[top1]`（无共享候选时用原构造），与 A 同为一次构造，但 check 没有过门槛。
- “B 冻结候选池”是预注册的 **B 臂最终口径**：候选上限 2，分别构造 `[top1]` 与 `[top1,top2]`，逐题合法取短；两批均过门槛。
- “A+B 再择短”是两臂结果的诊断组合，需要两臂都付成本，**不是 B 臂成绩**，不能用于本轮门槛或宣称单一机制收益。

### 分层结果（B 为冻结候选 Pool）

| 集合 / 分层 | n | A | B | Σ(A−B) | B 严格胜 | B 退步 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| dev independent | 8 | 1,603 | 1,594 | +9 | 5 | 2 |
| dev bands | 8 | 1,412 | 1,406 | +6 | 4 | 1 |
| dev compact | 8 | 938 | 942 | **−4** | 0 | 1 |
| check independent | 8 | 1,937 | 1,925 | +12 | 6 | 2 |
| check bands | 8 | 1,428 | 1,428 | 0 | 4 | 4 |
| check compact | 8 | 720 | 725 | **−5** | 2 | 5 |
| **dev 合计** | **24** | **3,953** | **3,942** | **+11** | **9** | **4** |
| **check 合计** | **24** | **4,085** | **4,078** | **+7** | **12** | **11** |

A 的 3 个分层单构造分别按 8 题计分；无跨层组合。B 的 compact 在 dev/check 都是净负，check bands 也打平，因此 +7/+11 主要来自 independent（以及 dev bands）的少数较大胜题；不能按小批平均外推 1,000 题。

## 共享枢纽与逐题净贡献

完整逐题表见 [rows.csv](rows.csv)（122 行，按 `run_id,split,route,arm,id,stage_order` 化开所有 A/B 候选；B 第一行含 Bloom 提议成本）和 [metrics.csv](metrics.csv)（48 行逐题 A/B、来源、枢纽、复用数与 CPU）。下表只列代表值：

| 集合 | 代表胜题（A→B） | 退步题（A→B） |
| --- | --- | --- |
| dev | `scored_0514` 227→223（+4）、`scored_0389` 189→185（+4）、`scored_0397` 193→190（+3）、`scored_0140` 176→173（+3） | `scored_0736` 127→131（−4）、`scored_0745` 195→198（−3）、`scored_0795` 192→194（−2）、`scored_0687` 243→244（−1） |
| check | `scored_0331` 265→259（+6）、`scored_0591` 141→137（+4）、`scored_0338` 192→188（+4）、`scored_0992` 280→277（+3） | `scored_0165` 262→266（−4）、`scored_0238` 150→153（−3）、`scored_0462` 129→132（−3）、`scored_0878` 165→167（−2）等 11 题 |

- 两批合计 122 行台账（A 48 行、B 74 行）满足：同题 `before→after` 连续，`program_sha256` 等于合并 CSV 的 `digest(json.loads(program))`，B 末行等于导出程序。A/B 的 `net_saved` 只记相对首个 R 候选的增量，已用 A−B 配对差另算总净省（R 无起始程序，首个 R 的 `net_saved=0`）。
- B 选择来源：dev `hub1` 14 题、`hub1+hub2` 1 题、无可用共享候选 9 题；check `hub1` 21 题、`hub1+hub2` 3 题。所有入选枢纽的共同依赖目标组均为 2 或 3 个（dev 组大小计数：8 个 2 目标、6 个 3 目标、1 个 2+3 双枢纽；check：6 个 2 目标、15 个 3 目标、2 个 2+2、1 个 3+3）。
- **共享不是空声明，但也不总被使用。** dev 有 15 次枢纽构造，实际被至少一个原目标祖先复用的有 15 个；复用数为 1 的 3 题、2 的 2 题、3 的 1 题、4/6 各 1 题，其余 7 个被 13–28 个目标复用。check 有 24 次枢纽构造，其中 **4 个枢纽未被任何原目标祖先使用**（`scored_0165`、`scored_0447`、`scored_0878`、`scored_0650`）；这些强制额外值只增加了输出/改变了搜索路径，不能按“图节点更少”或预测 gain 当作共享收益。check 的复用分布：0 的 4 个、1–4 的 9 个、6–10 的 3 个、16–31 的 8 个。

### 成本口径

- dev A 24.977 CPU 秒 / 25.351 墙钟秒；B 70.335 / 71.728。check A 33.191 / 34.061；B 82.101 / 84.001。单臂批量均 <180 CPU 秒，逐题均 <20 CPU 秒。
- B 每百 CPU 秒相对 A 净省：dev `+15.64` 步、check `+8.53` 步；若把 A+B 两臂成本都计入（只为跨臂诊断），为 `+11.54` / `+6.07` 步。B 的 CPU 记入 Bloom 提议和两个候选构造，不是只算最后选中者。

## 失败、限制与下一步

- **没有全量证据。** 本轮是 24+24 题官方子集（非未知测试集）；未跑 1,000 题 R，也未对 A/B R 做固定后处理，S/F/H 未测。不把 3,942/4,078 或 +11/+7 外推千题，更不称已超过 130,000 目标。没有改动默认 V12、`submissions/latest.json`、`main` 或 joint 归档，也未提交 Kaggle。
- **机制只证明“候选池口径”有效。** top1 单构造 check 为 −3；B 的通过依赖 2 个冻结共享配置的择短，且 B 成本约 2.5–2.8× A。若要求单构造机制必须在两批严格过门槛，本轮应视为**未稳定通过**；若按预注册 B 候选口径，则可提出扩样，但需用户另行确认。
- **分层风险。** compact 两批均负、check bands 打平；check 还有 4 个未复用的强制枢纽。扩样前若改 compact 规则或增加候选，必须重新预注册，不能拿本次 check 结果继续调参。P3 的调度诊断本轮未启动：没有出现“只降图节点、不降合法步数”的晋级主张；本轮也没有记录到调度失败需回收。P2 的 r22/多根裁决未启动。
- **复现与验证范围。** 已运行：`python -m py_compile research/v18-p1/*.py`、`cohorts.py --check`、`freeze.py` 哈希核对、两批 A/B 单进程交替、四份 `src/verify.py`、四份 `node research/joint-search/replay.cjs`、`analyze.py` 台账链与哈希断言。未运行千题、未改 `src/` 或 Web 模拟器，因此无需刷新 Web review。
- **官方数据未入库、未推送。** Kaggle Santa 2026 规则禁止将 Competition Data 再分发（[rules](https://www.kaggle.com/competitions/santa-2026/rules)）；`data/` 保持本地并继续被 Git 忽略，本轮也没有把官方题面、练习集或 `sample_submission.csv` 推送到远程。

## 复现入口

从 `competitions/santa-2026/` 执行（官方 `data/puzzles.csv` 需存在，SHA-256 如上；完整冻结值见 `../../research/v18-p1/frozen.json`）：

```sh
# 1) 冻结题单（可用 --check 核对已冻结文件）
python research/v18-p1/cohorts.py --copy experiments/v18-p1/cohorts
# 2) 工具：A 的 raw 研究构造器 + 生产 Bloom
python research/joint-search/build.py --out experiments/v18-p1/tools refine bands ladder
python src/algorithms/native/build.py
# 3) 预注册哈希清单（在跑 dev 之前）
python research/v18-p1/freeze.py --cohorts experiments/v18-p1/cohorts \
  --tools experiments/v18-p1/tools --out research/v18-p1/frozen.json
# 4) dev（通过后才运行 check，且只运行一次）
python research/v18-p1/run_batch.py --cohort experiments/v18-p1/cohorts/V18-P1-dev.csv \
  --split dev --out experiments/v18-p1/dev --frozen research/v18-p1/frozen.json
python research/v18-p1/run_batch.py --cohort experiments/v18-p1/cohorts/V18-P1-check.csv \
  --split check --out experiments/v18-p1/check --frozen research/v18-p1/frozen.json
# 5) 双回放与汇总
python src/verify.py experiments/v18-p1/cohorts/V18-P1-dev.csv experiments/v18-p1/dev/dev-A.csv
python src/verify.py experiments/v18-p1/cohorts/V18-P1-dev.csv experiments/v18-p1/dev/dev-B.csv
node research/joint-search/replay.cjs experiments/v18-p1/cohorts/V18-P1-dev.csv experiments/v18-p1/dev/dev-A.csv
node research/joint-search/replay.cjs experiments/v18-p1/cohorts/V18-P1-dev.csv experiments/v18-p1/dev/dev-B.csv
# check 同理把 split/路径替换为 check；然后
python research/v18-p1/analyze.py
```

`freeze.py` 会更新 `created_utc`，重跑预注册应保存原 `frozen.json`/提交作为冻结版本；dev/check 结果以 `docs/reports/v18-p1/` 下的冻结记录和本次输出为准。扩样前需用户明确确认，且需要另行冻结 1,000 题运行方案与固定后处理预算。
