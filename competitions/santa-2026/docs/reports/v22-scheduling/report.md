# v22 roadmap ③：同总 CPU 预算的逐题算力分配 A/B（dev 失败）

状态：**dev gate 未通过（原冻结协议为停止）。用户随后明确要求补跑 holdout；同一冻结
配置 100 题运行了一次，只作 report-only 复核，不是预注册门槛通过，也不推翻 dev 失败。**
本报告是完整、一次性的结果。

- 冻结时间：2026-12-22T16:39:22Z；首个 v21.6 在 cohort 上运行：2026-12-22T16:42:15Z；
  dev 结束：2026-12-22T16:42:40Z；用户要求的 report-only holdout：
  2026-12-22T16:48:27Z–16:51:16Z。
- baseline `experiments/merged-best-131535.csv`（SHA-256 `a220e2…e4e2`，score 131535）。
- dev 24 题：**H = A = B = 3327**，两臂都没有改善任何一题（saved_A = saved_B = 0）。
- holdout（dev gate 失败后按用户要求复核，report-only）：**H=11958，A=11957，
  B=11958，sum(A−B)=−1，B 胜/平/负 0/99/1**；同样不通过阈值（§4）。
- `sum(saved_B − saved_A) = sum(A − B) = 0`，严格 B 胜 0 题，去掉最大 B−A 后仍为 0；
  三个效应门槛全部失败。两臂的合法性、双回放、预算和测量门槛全部通过。
- 没有算子/flag/seed 变化；这是纯预算调度比较。dev 与 holdout 复核都没有观察到预算
  调度带来的正收益。

## 1. 冻结的协议（运行前写入）

文件：[research/v22-roadmap/scheduling/freeze.json](../../../research/v22-roadmap/scheduling/freeze.json)
（SHA-256 `048e52b4dc5550abb0c10b2a3932da3a6c345c4e68087613d9298f3146daf8a0`）。
输入、cohort、v21.6 二进制、库、verifier 和 replay 的 SHA-256 都绑定在 freeze 中；
`run.py check` 在运行前全部通过。

- 官方题 `data/puzzles.csv`：SHA-256 `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`。
- 冻结 cohort：dev 24（independent/bands/compact = 8/8/8），holdout 100（24/21/55）；
  cohort id 列表 hash 为 `1e0b44…d8d` / `502a1f…d574`。没有改动 cohort，也没有使用其他 id。
- 算子：同一 `experiments/v21-tools/v21_triwalk_pro`（SHA-256 `46c0cb…8aa1`），
  `--cpu --multi-temp --threads 1`，其余全部 v21.6 默认；两臂、探针和 top-up 都用
  同一 seed **20261228**。没有 `--two-stage-frac`、`--relax-regs`、shift-join 或任何
  register-relaxation 选项，也没有按探针选择 `top_op` 或切换算子。
- 并发：每波最多 8 个单线程 v21 进程（8 个 shard）；全程只有一轮，没有重试。

### 规则（只用历史日志设计）

对每题解析该次 v21 探针写出的日志行：
`probe_gain = −d`、`diversity = #{rb,mx,hc,beam : g>0}`、
`capped_sum_g = min(rb_g+mx_g+hc_g+beam_g, 500)`。

排序键（升序取前 K）：
`(-probe_gain, -diversity, -capped_sum_g, sha256(id))`，最后一项为固定 tie-break。
`K = N/4`：dev 取 6 题、holdout 取 25 题。

### 历史证据（仅历史 10 s v21 日志；没有用任何 v22 臂结果）

历史六轮 1000 题 10 s pass 存在逐题日志。取其中**默认算子、无 variants 的相邻转移**
p1→p2、p2→p3、p5→p6（p4 使用过 `--variants-jsonl`，且 p3→p4 中间还跨一次 top-200
30 s，所以只作稳健性参照）：

| 条件（来自前一 pass） | n | 后一 pass 再次 gain | 频率 |
|---|---:|---:|---:|
| 无 probe gain | 2756 | 154 | 5.6% |
| probe gain = 1 | 197 | 28 | 14.2% |
| probe gain = 2 | 35 | 8 | 22.9% |
| probe gain ≥ 3 | 12 | 3 | 25.0% |
| 无 gain 且 diversity = 4 | 2269 | 139 | 6.1% |
| 无 gain 且 diversity < 4 | 487 | 15 | 3.1% |

gain 的复现成功率随 `probe_gain` 单调上升；`diversity=4` 在零 gain 子集里也有约 2×
提升。`sum_g ≥ 1000` 的后续成功率为 2.0%（n=147），不具正向预测性，所以 sum-g 只作
第三排序键并 cap 在 500。把规则在历史上回溯到 top-quartile：三次默认转移的 24 题
cohort 预期 lift 分别为 +1.51、−0.19、+1.32 saved，均值只有 **+0.88 saved**；
含 p4 的五个转移均值为 +0.68。也就是说，即便历史证据方向一致，效应也很小，而 dev
gate 要求 `sum(A−B) ≥ 4` 是相当严格的。细节见
[history_evidence.json](../../../research/v22-roadmap/scheduling/history_evidence.json)
（脚本 [history_evidence.py](../../../research/v22-roadmap/scheduling/history_evidence.py)）。

重要限制：历史证据是 **10 s** pass 作为“探针代理”，不是本实验 **1 s** 探针的实测估计。
历史日志覆盖全部 1000 题（含 holdout 题的 ID），因此规则设计在历史上看得到所有题的
旧日志；本实验不是“未见题”的泛化声明。holdout 的 100 个 id 在运行前哈希冻结，且没有
用 holdout 臂结果选择规则。

## 2. 预算与 gate（冻结于运行前）

| stage | N | T（uniform/题） | 探针/题 | K = N/4 | top-up/选中题 | A 请求 CPU | B 请求 CPU |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 24 | 3 s | 1 s | 6 | 8 s | 24×3 = 72 s | 24×1 + 6×8 = 72 s |
| holdout（report-only 复核） | 100 | 3 s | 1 s | 25 | 8 s | 100×3 = 300 s | 100×1 + 25×8 = 300 s |

选中题共 9 s（1+8），未选中题 1 s；`N*T = N*t_probe + K*((N*T−N*t_probe)/K)` 精确成立。
用 `resource.getrusage(RUSAGE_CHILDREN)` 量所有 v21 子进程的真实 CPU。

dev gate（全部满足才算通过）：`sum(saved_B−saved_A) = sum(A−B) ≥ 4`；严格 `A−B>0` 至少
2 题；去掉最大一个 `A−B` 后和仍 `≥ 1`；请求 CPU 精确相等；实测 `B/A` 绝对相对偏差
≤ 0.02；两臂 Python `src/verify.py` 与 Node `research/joint-search/replay.cjs`
全部合法且两份 JSON 一致；无非法候选、无缺失/重复 shard 输出；探针字段 24/24 覆盖且
一致；恰好 top-up K 题。按原冻结协议 dev 失败即停止；之后按用户明确要求，用同一个
冻结规则/预算/阈值补跑 100 题 holdout 一次，只作 report-only 复核（§4），不算原协议
gate 通过。

## 3. dev 结果

命令：`cd competitions/santa-2026 && python3 research/v22-roadmap/scheduling/run.py dev`
（只跑一次）。选中的 6 题（所有 24 题探针 gain 均为 0，所以按 diversity 再按 capped
sum-g 取前 6；6 题均为 diversity=4）：

| rank | id | stratum | H | probe gain | diversity | sum_g | capped sum_g |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | scored_0515 | compact | 26 | 0 | 4 | 395 | 395 |
| 2 | scored_0287 | bands | 179 | 0 | 4 | 86 | 86 |
| 3 | scored_0144 | compact | 110 | 0 | 4 | 74 | 74 |
| 4 | scored_0903 | bands | 151 | 0 | 4 | 56 | 56 |
| 5 | scored_0989 | independent | 81 | 0 | 4 | 53 | 53 |
| 6 | scored_0723 | compact | 90 | 0 | 4 | 32 | 32 |

24 题的探针 diversity 分布：4×7 题、3×12 题、2×4 题、0×1 题；probe gain 全是 0。
其中 scored_0887 的原始 sum_g=28672，但 diversity=2，capped sum_g=500，排第 20，
未入选——体现了“capped sum-g 只作 tie-break、不越过 diversity”的规则。

**总和**

| | H | A（uniform） | B（adaptive） | saved |
|---|---:|---:|---:|---:|
| 合计 | 3327 | 3327 | 3327 | A: 0，B: 0 |

- `sum(A−B) = 0`（gate 要求 ≥ 4）→ **失败**。
- 严格 B 胜：0 题（要求 ≥ 2）→ **失败**；B 负：0；平：24。
- 去掉最大 B−A（0）后仍为 0（要求 ≥ 1）→ **失败**。
- 24 题的 `A_source` 与 `B_source` 全部是 `baseline`；`A.csv`、`B.csv` 与
  `subset_input.csv`（逐题 baseline）**字节完全相同**，SHA-256 均为 `4c6f47…849f`，
  因此两臂与 baseline 逐题等长，合计 3327。
- 这不是优化器在某个题上“换到了更短但无效”的候选：无非法候选、无缺失，全部
  accepted 长度保持不变。

**结构与覆盖（全部通过）**

- A：24/24 行；B：探针 24/24、top-up 6/6；缺失 0、重复 0、非法候选 0。
- 探针一致性 24/24：日志的 old 等于 baseline 长度、`new = old + d`、输出长度一致。
- 请求 CPU：A 72.0 s，B 24.0 + 48.0 = 72.0 s（完全相等）。
- 实测 CPU（`RUSAGE_CHILDREN`）：A **72.0853 s**，B **24.1201 + 48.0346 = 72.1547 s**；
  `B/A = 1.000963`，绝对相对偏差 **0.096%**（≤ 2%，通过）。
- wall time：A 11.456 s；B probe 3.870 s + top-up 9.435 s（仅记录；8 并发）。
- 双验证：`python src/verify.py` 与 `node research/joint-search/replay.cjs` 对 A、B
  均为 24/24 validated、score 3327、max_steps 224；两份 JSON 字段一致
  （sha、puzzles sha 均一致），simulator sha `af0229…ad08` 与 freeze 一致。
  JSON 见 `validation/dev-{A,B}.{python,bigint}.json`。

**gate 逐项**：`sum_delta_ge_min=false`、`strict_B_wins_ge_min=false`、
`sum_delta_excluding_largest_ge_min=false`；其余 11 项（CPU 2% 内、请求相等、两个
verifier、JSON 一致、ids、无非法、无缺失、无重复、探针覆盖、恰好 K 个 top-up）全部 true。

完整数字见 [dev.json](dev.json)、[summary.json](summary.json)；
逐题见 [ledger.json](ledger.json) / [ledger.csv](ledger.csv)。

## 4. holdout（门槛失败后按用户要求复核）

**dev gate 失败后，用户明确要求在留出题上与均匀分配对比；因此使用完全相同的冻结配置
（同一规则、预算、阈值、seed 和 cohort）补跑 100 题 holdout 一次。** 该次由
`python3 research/v22-roadmap/scheduling/run.py holdout-report-only` 执行，并在
`summary.json` 的 `protocol_deviation` / `protocol_outcome` 和 `holdout.json` 的
`protocol_note` 中记录为 **report-only / confirmatory re-check**：这不是原预注册协议
的 gate 通过，也不推翻 dev 失败。运行窗口 2026-12-22T16:48:27Z–16:51:16Z。

- 配置不变：N=100，K=25，T=3，t_probe=1，选中题 top-up 8 s；请求 CPU
  A=100×3=300 s，B=100×1+25×8=300 s；seed 20261228；同一 v21.6 flags。
- 探针 100 题 `gain` 全部为 0；选中的 25 题都是 diversity=4（按 diversity →
  capped sum-g → sha256 取前 25），完整列表见 `holdout.json` / `ledger`。
- **总和：H=11958，A=11957，B=11958；saved_A=1，saved_B=0；sum(A−B)=−1。**
- **B 对 A 的胜/平/负 = 0/99/1**（`strict_B_wins=0`，`ties=99`，
  `strict_B_losses=1`）。唯一差异是 `scored_0483`（independent，H=167，A=166，
  B=167）：uniform 的 3 s 找到 −1，而 adaptive 没有；该题探针 gain=0、diversity=2、
  排名 91，未进入 top 25。B 臂 100 题全部等于 baseline（`B_source=baseline`）。
- holdout 自身在**同一阈值**下：sum_delta −1 < 4、strict B wins 0 < 2、去掉最大
  B−A 后仍为 −1 < 1 → **effect 门槛失败**；其余 11 个技术项（CPU、合法性、双回放、
  覆盖等）全部通过。
- 实测 CPU：A **300.2262 s**；B **100.2427 + 200.0736 = 300.3163 s**；
  `B/A=1.000300`（绝对相对偏差 0.030%，通过 ±2%）；请求 300=300。wall：A 80.108 s；
  B probe 27.538 s + top-up 61.134 s（8 并发）。
- 双 replay：Python `src/verify.py` 与 Node `research/joint-search/replay.cjs` 对两臂
  均 **100/100 validated**；score A=11957、B=11958，max_steps 263；两份 JSON 字段
  一致（submission SHA-256：A `5d6b40…fc49`，B `3f3afd…ec6c`；puzzles SHA-256
  `702195…29cb`），simulator SHA-256 与 freeze 一致。无非法候选、无缺失/重复 shard；
  探针一致性 100/100。
- 逐题 ledger：`docs/reports/v22-scheduling/ledger.json` / `ledger.csv`（现共 124 行：
  24 dev + 100 holdout，带 `stage` 列）；stage 结果 `holdout.json`；验证 JSON
  `validation/holdout-{A,B}.{python,bigint}.json`。

结论：即便按用户要求补看 holdout，adaptive（把剩余预算集中给探针排序的 top 25）仍没有
优于 uniform；这 −1 是 uniform 在一题上找到 −1。dev 为 0、holdout 为 −1，**两个
cohort 都不支持预算调度机制**；holdout 是报告性复核，不是门槛通过。

## 5. 解释与限制

- 这是**同一算法**、同一 seed、同一 flag 下的预算调度比较；差异只能来自 CPU 的逐题
  分配。dev 两臂与 baseline 都逐题等长（合计 3327）；补看的 holdout 中 uniform 只在
  `scored_0483` 上省 1，而 adaptive 没有改善（sum(A−B)=−1）。没有任何“算法收益”可
  宣称；预算调度在两组合计上也未见正收益。这是**负结果**。
- 统计功效很低：N=24 dev + N=100 holdout，均单 seed、单次运行、不重试；历史
  top-quartile 回测的预期 lift 仅 +0.88 saved/24 题，而预登记的 gate 要求
  `sum(A−B) ≥ 4` 并要求至少 2 个严格胜。零结果不能被解释为“证明无效应”，只能说明
  在这两个 cohort、3 s 预算下没有观察到。
- 历史证据来自 10 s 日志，实际探针是 1 s；1 s 的 `g` 计数和 10 s 的分布不可直接
  等同。dev 探针 24 题、holdout 探针 100 题全部 `gain=0` 可能就是该预算下的饱和信号。
- 历史日志覆盖全 1000 题（含 holdout ID）；holdout 是哈希冻结的复现集，不是未见题
  泛化集。今后若要声称泛化，需要新的未见题 cohort。
- 实测 CPU 都包含 v21 时间片粒度造成的极小超额：dev A +0.085 s / B +0.155 s
  （比值 1.000963），holdout A +0.226 s / B +0.316 s（比值 1.000300）；都通过预登记
  ±2%。请求预算精确为 dev 72 s/臂、holdout 300 s/臂。
- 没有第二个 seed、没有重跑；holdout 只在用户明确要求后以 report-only 方式运行一次。
  没有改动 freeze（SHA-256 仍 `048e52…f8a0`）、baseline、提交指针或 `src/`；
  没有 commit 或 push。

## 6. 复现

```sh
cd competitions/santa-2026

# 只读检查（不运行 v21）
python3 research/v22-roadmap/scheduling/run.py check

# dev（只允许一次；当前已存在 dev 产物，再跑会拒绝覆盖）
python3 research/v22-roadmap/scheduling/run.py dev

# 原冻结协议 dev gate 失败即停止；本次 holdout 是用户明确要求的 report-only 复核：
python3 research/v22-roadmap/scheduling/run.py holdout-report-only

# 从现有 dev.json、holdout.json 重建 summary 和 ledger（不跑 v21）
python3 research/v22-roadmap/scheduling/run.py finalize

# 独立验证（本次已运行并保存 JSON 的两组命令）
python3 src/verify.py experiments/v22-roadmap/scheduling/dev/subset_puzzles.csv \
  experiments/v22-roadmap/scheduling/dev/A.csv \
  --report docs/reports/v22-scheduling/validation/dev-A.python.json
node research/joint-search/replay.cjs \
  experiments/v22-roadmap/scheduling/dev/subset_puzzles.csv \
  experiments/v22-roadmap/scheduling/dev/A.csv \
  > docs/reports/v22-scheduling/validation/dev-A.bigint.json
# B 同理，把 A.csv 换成 B.csv，报告名换成 dev-B.*
# holdout 的同样验证命令见 experiments/v22-roadmap/scheduling/holdout/ 下的 A.csv、B.csv
```

固定 seed 20261228；v21.6 `--cpu --multi-temp --threads 1`（其余默认），每波最多
8 个单线程进程；请求 CPU 为 dev 24×3=72 s/臂、holdout 复核 100×3=300 s/臂。

## 7. 文件索引

- 冻结：`research/v22-roadmap/scheduling/freeze.json`、`README.md`、
  `history_evidence.json`、`history_evidence.py`、`run.py`
- 结果：`docs/reports/v22-scheduling/report.md`（本文件）、`summary.json`、
  `dev.json`、`holdout.json`、`ledger.{json,csv}`（124 行）、
  `validation/dev-{A,B}.{python,bigint}.json`、
  `validation/holdout-{A,B}.{python,bigint}.json`
- 被 git 忽略的原始产物：`experiments/v22-roadmap/scheduling/dev/` 与
  `experiments/v22-roadmap/scheduling/holdout/`（各 22 个非空 shard 的日志/输入/输出、
  `A.csv`、`B.csv`、`subset_*.csv`、`started.json`）；分 shard 日志和 top-up 输入也
  在该目录，可逐行复核探针字段。
- 没有修改 `src/`、默认求解器、`submissions/latest.json`、`submissions/` 或任何
  既有文件；没有 commit / push。
