# 实验记录　E1-dev：原始分数 R 基线 A 与等尝试预算构造变化 B

**结论：开发门槛未通过 → 停止，不跑 check。**
正式 B（4+4 组合，副臂 ladder44raw / bands ladder710549）总分 **4,111** vs A **4,105**：`Σ(A−B) = −6`（B 多 6 步），
B 胜/平/负 = 7/10/7。改善题数 7 ≥ 3，但净省 −6 < 6，门槛 `净省≥6 且改善≥3` 不成立。
状态：E1 / 开发 / scout（未跑 check，未做导出后优化，未改共享文件）。

## 开始前冻结

| 项目 | 本轮 |
| --- | --- |
| 编号与状态 | E1 / 开发（scout） |
| 可否定判断 | 同题、同 8 次构造尝试、零 polish、仅题面时，「4 次主构造器 + 4 次 ladder44 副臂」逐题择短能否比「主构造器 8 次」净省 ≥6 步且 ≥3 题改善？否则停止。 |
| 路线 / 阶段 | R 纯构造；从空目录开始（无父程序、无历史答案）；无内层 walk/polish、无导出后优化 |
| 代码与环境 | 分支 `research/santa-roadmap` @ `8208093bca77345afa9a2169fd15d0433756de95`；工作树干净（本目录被 `competitions/santa-2026/.gitignore` 的 `/experiments/` 忽略，未提交）；Python 3.13.2，node v20.17.0，Apple clang 21.0.0 (`-O3 -std=c++17`)，arm64 macOS，10 核 / 16 GB；`--jobs 1` 单进程 |
| 工具 | `research/joint-search/build.py --out experiments/v17-e1-scout/tools`：refine `b008555e…`、bands `3e04a537…`、ladder `b27f06da…`、latent `23409215…`（完整 SHA/源码哈希见 `tools/*.json`） |
| 题面与分组 | `experiments/roadmap-cohorts-v1/E1-dev.csv` SHA-256 `ca79425b…`（24 题；ids SHA `146387c4…`）。1–8 independent、9–16 bands、17–24 compact（`prepare.py` 用 `inputs.starts/has_band` 核实）。三组 subset 与 SHA 见 `prepared.json` |
| 父输入清单 | **无**。所有 `run.py` 调用不含 `--input`；11 个 run（9 个正式 A/B 臂 + 2 个 B0 诊断 run）的 `raw/*.json` 的 `fingerprint.inputs == []`、`pre_search == null`；`logs/*.meta.json` 的 argv 无 `--input` |
| A | 见下「配置」；params[0]=8、params[3]=polish=0；seed 按 stages.jsonl |
| B | 正式 B = 4 次主构造器 + 4 次 ladder44raw，逐题取较短（等长保留主臂）；B0 = 先冻结的 latent/productraw 版，因 latent coverage 早退实际不足 8 次，仅作诊断（见「偏离」） |
| 停止条件 | 开发门槛 `Σ(A−B)≥6` 且 B 严格改善题数 ≥3；未过则停止、不跑 check、不扩样 |
| 复现入口 | 见「复现命令」；配置见 `PROTOCOL.md`；逐题来源 `rows.csv`；汇总 `summary.json`；验证 `validation.json` |

### A / B 实际配置（`--jobs 1`，仅题面，polish=0）

| 组 | A（8 次） | 正式 B 主臂（4 次） | 正式 B 副臂（4 次） |
| --- | --- | --- | --- |
| independent | refine seed 84974 `8 16 1 0 0.69 31 48` | refine 同 seed `4 16 1 0 0.69 31 48` | ladder seed 878758 `4 9 1 0 0.57 31`（ladder44raw） |
| bands | bands seed 524944 `8 12 1 0 0.65 31 38` | bands 同 seed `4 12 1 0 0.65 31 38` | ladder seed 710549 `4 13 1 0 0.52 31`（compactraw 参数） |
| compact | ladder seed 710549 `8 13 1 0 0.52 31` | ladder 同 seed `4 13 1 0 0.52 31` | ladder seed 878758 `4 9 1 0 0.57 31`（ladder44raw） |

尝试抽取/子种子（详见 `PROTOCOL.md` 与 `rows.csv` 的 `seed` 列）：子种子
`(seed + int(sha256(json.dumps(id))[:8],16)) & 0xffffffff`；refine/ladder/latent 在一个 `Random` 流里连续跑 j 次，
bands 每次尝试独立子种子 `child_seed + 0x9e3779b97f4a7c15*j`。所有臂 `lower>0`，未因命中下界早退；ladder mode=31 ⇒ 恒为 `tries` 次。
正式 B 共 6 个臂命令：`B-independent-rich`、`B-independent-ladder44`、`B-bands-bands`、`B-bands-ladder`、
`B-compact-ladder`、`B-compact-ladder44`；逐题取较短，等长保留主臂（refine / bands / ladder）。逐题两臂步数与来源见 `rows.csv`。

## 结果与成本

| 集合 / 路线 / A 或 B | 题数 / 合法 | R（单构造 / 组合） | S | F | H | CPU 秒 / 墙钟秒 | 失败 / 超时 | 输出及 SHA-256 |
| --- | --- | ---: | --- | --- | --- | ---: | ---: | --- |
| E1-dev / R / A | 24 / 24 | 4105（单构造器） | — | — | — | 35.898 / 37.785 | 0 / 0 | `A-merged.csv` `3eb72b5a918097af4d5bf7a6f76af1aeccc5c805d371f6bb291e80c453096ba3` |
| E1-dev / R / **正式 B** | 24 / 24 | 4111（4+4 组合择短） | — | — | — | 21.351 / 21.458 | 0 / 0 | `B-merged.csv` `ae4515e547dd116be8cc66c5fff8080cd6e5998c485b8fb2d51b244b9d025e47` |
| E1-dev / R / B0（诊断，非等预算） | 24 / 24 | 4129（4+4，latent 早退） | — | — | — | 18.599 / 20.865 | 0 / 0 | `B0-merged.csv` `45755a798dcd1a5b89431e202c22481a806977edc48a04ae6787c56aea7dbb9d` |

- 逐题最大步数：A 298，正式 B 298（均为 scored_0255）；B0 298。
- 合法性：三份 CSV 均通过 `src/verify.py` 与 `node replay.cjs`，24/24 valid，score 两边一致（`validation.json`）。回放题面为 `E1-dev.csv` 本身（24 行子集；`replay.cjs` 按输入题面行数校验，支持子集，无需 1000 题）。
- 分组小计（正式 B）：

| 组 | A | B | Σ(A−B) | B 胜/平/负 | max A / max B |
| --- | ---: | ---: | ---: | --- | --- |
| independent | 1920 | 1928 | −8 | 2 / 3 / 3 | 298 / 298 |
| bands | 1446 | 1451 | −5 | 1 / 4 / 3 | 229 / 229 |
| compact | 739 | 732 | **+7** | 4 / 3 / 1 | 127 / 128 |
| **合计** | **4105** | **4111** | **−6** | **7 / 10 / 7** | 298 / 298 |

| 同题配对 | B 胜 / 平 / 负 | Σ(A−B) | Σ(A−min(A,B)) | B 每百 CPU 秒相对起点净省 | 可用第二起点题数 |
| --- | --- | ---: | ---: | ---: | ---: |
| 正式 B（ladder44 副臂） | 7 / 10 / 7 | **−6** | 14 | −28.1 | 24（副臂给出 9 个更优候选，其中 7 个优于 A） |
| B0（latent 副臂，诊断） | 1 / 12 / 11 | −24 | 1 | −129.0 | 24（仅 4 题副臂优于主臂，1 题优于 A） |

- `Σ(A−min(A,B)) = 14`：若同时拥有 A 与正式 B 再逐题择短，可到 **4091**；但 B 需要额外 21.351 CPU s，
  且这只是诊断（不能把 min 当本轮 B 的成绩）。
- 成本拆分（正式 B）：主臂 13.508 CPU s → 4138（比 A 多 33 步）；副臂 7.843 CPU s 追回 27 步 → 4111。
  即 **4 次主臂本身已比 8 次差 33 步，副臂只补回 27 步**；等预算拆分会损失主构造器后半段尝试。
- 加 A+B 两套的完整成本：57.249 CPU s / 59.243 墙钟秒；B 每百 CPU 秒相对 A 净省 −28.1 步。
- 无失败/超时/非法；所有臂 returncode 0。

## 逐题来源与净贡献

`rows.csv` 按模板表头逐题记录：A 一行（`stage_order=1`）、B 两行（`stage_order=1` 主臂 → `stage_order=2` 副臂 → 择短；
`before/after` 逐行衔接，B 的 `net_saved` 合计 27 = 4138→4111 的副臂获益（B0 诊断臂为 4138→4129，+9）；A 合计 0）。
逐题来源/净贡献核对：A `Σnet_saved = 0`；B `Σnet_saved = 27`（4138→4111；B0 为 4138→4129，+9）；`before_steps` 链 0 处断裂；末行 `program_sha256` 与 `A/B/B0-merged.csv` 一致。

| id | 组 | A | B | A−B | B 主臂 | B 副臂 | 选用 | 来源 / lineage |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| scored_0001 | independent | 248 | 246 | +2 | 250 | 246 | 副臂 | richraw=250>ladder44raw=246 |
| scored_0502 | independent | 176 | 178 | −2 | 178 | 179 | 主臂 | richraw=178 |
| scored_0859 | independent | 233 | 233 | 0 | 233 | 236 | 主臂（平 A） | richraw=233 |
| scored_0445 | independent | 248 | 245 | +3 | 251 | 245 | 副臂 | richraw=251>ladder44raw=245 |
| scored_0255 | independent | 298 | 298 | 0 | 298 | 310 | 主臂（平 A） | richraw=298 |
| scored_0837 | independent | 239 | 244 | −5 | 244 | 248 | 主臂 | richraw=244 |
| scored_0209 | independent | 234 | 234 | 0 | 234 | 236 | 主臂（平 A） | richraw=234 |
| scored_0799 | independent | 244 | 250 | −6 | 250 | 250 | 主臂（等长） | richraw=250 |
| scored_0531 | bands | 192 | 195 | −3 | 198 | 195 | 副臂 | bands88raw=198>compactraw=195 |
| scored_0413 | bands | 159 | 159 | 0 | 159 | 165 | 主臂（平 A） | bands88raw=159 |
| scored_0504 | bands | 192 | 191 | +1 | 193 | 191 | 副臂 | bands88raw=193>compactraw=191 |
| scored_0369 | bands | 229 | 229 | 0 | 229 | 234 | 主臂（平 A） | bands88raw=229 |
| scored_0047 | bands | 178 | 178 | 0 | 178 | 181 | 主臂（平 A） | bands88raw=178 |
| scored_0739 | bands | 164 | 166 | −2 | 166 | 168 | 主臂 | bands88raw=166 |
| scored_0062 | bands | 159 | 159 | 0 | 159 | 163 | 主臂（平 A） | bands88raw=159 |
| scored_0045 | bands | 173 | 174 | −1 | 174 | 176 | 主臂 | bands88raw=174 |
| scored_0787 | compact | 112 | 108 | +4 | 114 | 108 | 副臂 | compactraw=114>ladder44raw=108 |
| scored_0548 | compact | 41 | 41 | 0 | 41 | 42 | 主臂（平 A） | compactraw=41 |
| scored_0135 | compact | 102 | 101 | +1 | 102 | 101 | 副臂 | compactraw=102>ladder44raw=101 |
| scored_0419 | compact | 28 | 26 | +2 | 28 | 26 | 副臂 | compactraw=28>ladder44raw=26 |
| scored_0652 | compact | 109 | 108 | +1 | 109 | 108 | 副臂 | compactraw=109>ladder44raw=108 |
| scored_0199 | compact | 106 | 106 | 0 | 106 | 110 | 主臂（平 A） | compactraw=106 |
| scored_0191 | compact | 114 | 114 | 0 | 116 | 114 | 副臂（平 A） | compactraw=116>ladder44raw=114 |
| scored_0247 | compact | 127 | 128 | −1 | 128 | 128 | 主臂（等长） | compactraw=128 |

### 哪些题 B 明显受益 / 受损

- **受益**（7 题，全部由副臂贡献：6 题来自 ladder44raw，1 题 scored_0504 来自 bands 的 ladder(710549)/compactraw）：compact **scored_0787 112→108（−4）**、independent **scored_0445 248→245（−3）**、
  independent scored_0001 248→246（−2）、compact scored_0419 28→26（−2）、bands scored_0504 192→191（−1）、
  compact scored_0135 102→101（−1）、compact scored_0652 109→108（−1）；另 scored_0191 经副臂 116→114 追平 A。
- **受损**（7 题）：independent **scored_0799 244→250（+6）**、**scored_0837 239→244（+5）**、bands **scored_0531 192→195（+3）**、
  independent scored_0502 176→178（+2）、bands scored_0739 164→166（+2）、bands scored_0045 173→174（+1）、compact scored_0247 127→128（+1）。
- 结构：B 的 7 个胜题全部来自副臂；主臂（A 的前 4 次尝试）的逐题最好值从未优于 A 的 8 次最好值（只能追平或更差）。
  副臂在 9 题上优于主臂，但只在 7 题上优于 A（scored_0531 195 仍差于 A 的 192，scored_0191 仅追平）。
- 分组上只有 **compact** 净正（+7，4 胜 3 平 1 负），但 independent（−8）与 bands（−5）把总分拖回 −6。

## 偏离与失败/限制

1. **B0 不是等尝试预算（已改正式 B）**：先按 lead 的首个建议跑 latent/productraw 副臂。审计 `raw/*.json` 发现
   `latent.cpp` 的 `attempts = model.coverage >= 4 ? tries : 1`：B0 中 independent 7/8、compact 5/8（共 12/24）题
   实际只跑 **1 次** latent 尝试（合计 4+1=5 次，而非 8 次）。B0 只作诊断（4129，Σ=−24）。
   正式 B 改用 lead 同时给出的备选 ladder44raw（mode=31 不早退，恒 4 次），满足每题 8 次；**门槛按正式 B 判定**。
2. **未按题交替 A/B**：A 先按组整批跑完（3 条命令），再跑 B 各臂（6 条命令）；同一机器上另有并发任务
   （load avg ≈4–5）。构造器无墙钟分支、结果由 seed 决定，故成绩不受影响；wall 秒受负载影响，CPU 秒更可复现。
   同一组内 A 与 B 都是 `--jobs 1`，无 `--take`。
3. **缩小预算**：A 的 8 次是 stages 全预算（refine 96 / bands 88 / ladder 176 / ladder44 44）的缩小对照；
   绝对分不能外推千题，也不代表 `rawwhole`。
4. **B 的副臂属于域外/同族**：ladder44raw 原 domain 是 structured（start≤40），本轮用于 independent 是域外测试；
   compact 的副臂 ladder44raw 与主臂 compactraw 同族（ladder）但 seed/params 不同。latent coverage gating 说明
   productraw 这个副臂在本批上不是严格等预算。
5. **回放是 24 题子集**：`verify.py`/`replay.cjs` 均以 `E1-dev.csv` 为题面，24/24 合法，模拟器 SHA `af0229ad…`；
   未做 1000 题全量双回放（本轮不跑全量）。`replay.cjs` 直接支持子集题面，无需绕路。
6. **未跑 check、未做后处理**：按停止条件不跑 E1-check；两套 R 均未接导出后优化（未测 S/F/H）。
7. **B 只有一种组合**：只测了 4+4 一种分配（以及 B0 的 latent 变体），不能推出所有构造变化都无增益；
   门槛不通过只说明这条具体变化不值得晋级。
8. 逐题 `cpu_seconds` 未按题拆分（`run.py` 只给组级汇总），`rows.csv` 该列留空；组级耗时见上表与 `logs/*.meta.json`。

## 结论与下一步

- **本轮选择：停止。** 正式 B 对 A 改善 7 题（≥3），但 `Σ(A−B) = −6`，未达净省 ≥6 步；且 B 的收益全部来自副臂，
  代价是主臂从 8 次降到 4 次（主臂单独 4138，比 A 差 33 步）。**不建议跑 check**，也不建议按当前形式扩样。
- 值得记录的正信号：compact 组 4 胜 3 平 1 负、净省 7 步（ladder44raw 与 compactraw 互补）；但这是 8 题分组，
  且其他两组拖累，不能据此单独晋级。
- 若要再开 E1 小批，需要新证据/新变化：(a) 不削减主构造器预算的等预算组合（例如把总预算翻倍到 16+16，检查互补性是否随尝试数增大才显现）；
  (b) 只在 compact 分层做更大样本的 ladder44raw 互补性验证（需另取题，不能复用本批）；(c) 换一个不受 coverage 早退影响的副臂。
  在只有「4+4 拆分」证据时，无需重试相同配置。

## 复现命令

从 `competitions/santa-2026/` 执行（产物只写 `experiments/v17-e1-scout/`）：

```sh
# 0. 工具与题面子集（已完成；见日志）
python research/joint-search/build.py --out experiments/v17-e1-scout/tools refine bands ladder latent
python experiments/v17-e1-scout/prepare.py

# 1. A
python experiments/v17-e1-scout/run_arm.py A-independent independent.csv refine 84974 8 16 1 0 0.69 31 48
python experiments/v17-e1-scout/run_arm.py A-bands bands.csv bands 524944 8 12 1 0 0.65 31 38
python experiments/v17-e1-scout/run_arm.py A-compact compact.csv ladder 710549 8 13 1 0 0.52 31

# 2. 正式 B 的六个臂（B0 诊断臂：B-independent-product / B-compact-product，参数见 PROTOCOL.md）
python experiments/v17-e1-scout/run_arm.py B-independent-rich independent.csv refine 84974 4 16 1 0 0.69 31 48
python experiments/v17-e1-scout/run_arm.py B-independent-ladder44 independent.csv ladder 878758 4 9 1 0 0.57 31
python experiments/v17-e1-scout/run_arm.py B-bands-bands bands.csv bands 524944 4 12 1 0 0.65 31 38
python experiments/v17-e1-scout/run_arm.py B-bands-ladder bands.csv ladder 710549 4 13 1 0 0.52 31
python experiments/v17-e1-scout/run_arm.py B-compact-ladder compact.csv ladder 710549 4 13 1 0 0.52 31
python experiments/v17-e1-scout/run_arm.py B-compact-ladder44 compact.csv ladder 878758 4 9 1 0 0.57 31

# 3. 合并/比较/双回放
python experiments/v17-e1-scout/merge_compare.py
python experiments/v17-e1-scout/validate.py
```

关键产物（均在本目录）：`A-merged.csv`、`B-merged.csv`、`B0-merged.csv`、`rows.csv`、`summary.json`、
`validation.json`、`PROTOCOL.md`、`raw/`（11 个 run CSV+JSON+work）、`logs/`（11 份日志与耗时）、`tools/`（4 个内核与 manifest）、`subsets/`。
