# v26 blocked-hub：外部引用阻塞 + 一个新中间值（dev 未过门槛，停止）

2026-12-24，`research/santa-roadmap` worktree，baseline 提交 `bfe3428`。
本地研究；**未改 main、默认求解器、`submissions/latest.json`，未提交 Kaggle、未推送**。
**结论：24 题 dev gate 失败；按预先协议不运行 24 题 check，不扩千题，不扫种子。**

## 1. 接续状态与 0921

- `git ls-remote origin refs/heads/research/santa-roadmap` 为 `ca45d5a`，与本地
  tracking 一致；本地 worktree 领先 9 个已有提交（HEAD `bfe3428`）原样保留。
  本轮未推送、未改 main、未改 latest。
- 当前可核验研究候选：`experiments/v23-next/merged-v23-best-131390.csv`，实际
  **131,393**，SHA-256 `2851f5b1…0968`，1,000/1,000 双回放。正式归档仍是
  131,590（`submissions/latest.json`）。口径相应为：V19 从零 137,031、独立续优化
  133,287、正式混合归档 131,590、当前混合研究候选 131,393。
- 附包的 `win.csv` 仍可用；`merged-best-131535.csv` 的 SHA-256 正是
  `a220e2fd…e4e2`。按附包 `apply_0921.py` 实跑，131,535 → **131,534**
  （SHA-256 `c80c337b…cf88`），Python 与 BigInt 双回放均 1,000/1,000；
  回执在 [0921-check.json](0921-check.json) / [0921-patch-before-after.json](0921-patch-before-after.json)。
  但**当前 131,393 候选的 scored_0921 已经是 163 步**（v23 variants 来源，
  `docs/reports/v23-next/sources.csv` 的 `164→163, source=variants`），且这与
  Zip win.csv 的 163 步程序**不是同一程序**。所以不把旧的 131,534 覆盖到当前
  候选；它只作为附包 SHA 与 apply 脚本的核验回执（不得宣称它是新最优）。

## 2. 唯一假设与旧操作的区别

**假设**：能否在两图（H 的值图与 V19 从零的值图）之外，**合成一个新中间值 h**，
使一个原本过贵的替换，连带消去更多旧节点？

`h` 必须**不在 H∪V19 的任何值中**，由剩余值一步四则运算合成；其所有构造成本计入。
流程是先统计真实替换时阻碍旧节点删除的外部引用，再围绕外部引用选局部子图，
允许改变**多个使用者的配方**，并检查整图可达/无环与合法调度。

与现有操作的区别：

| 旧操作 | 与本轮的不同 |
|---|---|
| `joint-grafts` | 只搬 donor 已有配方/闭包包；不造两图以外的新值 |
| `mixed-bridge` | 只在两个独占目标分支之间找同一个二跳 h（逆解交集），固定出口、限定分支 |
| `v21` | 随机值集退火 + cone/rebuild 的混合移动；不是“被阻塞值的所有直接消费者共享一个新 h”的确定性枚举 |
| `v24 union-exact` | 固定 U 内全部现有派生的最少闭包 MILP，不允许 U 外的新值 |
| `v25 cone-surgery` | 只对 ≤3 个 target 的独占锥、1–2 步 shortcut 池；未按外部直接消费者选局部子图 |

## 3. 先统计：真实替换被哪些外部引用阻塞

`blockers.py` 对 dev 24 题（H = 131,393，O = V19 从零 137,031）：

| 统计（全部 24 题合计） | 值 |
|---|---:|
| H 值总数 | 3,098 |
| 直接消费者 ≥2 的旧值 | 1,468 |
| 删除一个值后仍被其它直接引用保住的“多余引用” Σ(deg−1) | 3,129 |
| 单个值的最大直接消费者数 | 182（初值/公共值） |
| H∩O 中配方不同的共享值（direct graft 候选） | 847 |
| graft 后整图成环/缺失 | 65 |
| graft 后严格小于 H | **0** |
| graft 后仍需保留的旧祖先（被阻塞的旧节点） | 23,381 |
| 这些保留旧祖先的外部直接消费者引用数 | 47,045 |

计数定义：`blocked_extra_refs = Σ_v max(0, outdeg_H(v)−1)`；graft = `v∈H∩O` 且配方不同，
把 `H[v]` 换成 `O[v]` 并递归导入 O-only 缺失祖先；`graft_blocked_nodes` 是 graft 后
仍被需要、且在 H 的 v 的旧祖先闭包中的旧值（不含 v）；`graft_external_refs` 是这些
旧祖先在 graft 图中的、落在旧祖先闭包外的直接消费者引用。完整逐题在
[blockers-dev.json](blockers-dev.json)。**关键观察：847 个 donor 替换全部严格变贵或成环；
大量旧节点仍被外部直接引用保住——所以“换多个使用者”的局部子图值得单测。**

## 4. 冻结样本与门槛

`freeze.py` 把 1,000 题减去已记录的 v22 排除表、v22 dev/holdout、v23 signal、
v23 gap200、Zip testcut dev 24 + prior 12，余池 **384**（independent 27 / bands 42 /
compact 315）。按 `SHA-256("santa-v26-blocked-hub-v1|" + id)` 分层排序：
dev = 前 8/8/8 = 24 题；check = 再 8/8/8 = 24 题；**check 没有解锁、没有运行**。
（所有 1,000 题都参加过更早的 v21 全量 pass；“未使用”只指未进入已记录的结构实验样本。）

冻结：[freeze.json](../../../research/v26-blocked-hub/freeze.json)（SHA-256
`4423c02f…bea0`），dev ids 哈希 `59b42dcb…7ac8`。预注册门槛（每臂 10 CPU s/题，
硬 12）：对 v21、旧 joint-grafts、禁新值三对照**各自**要求 dev 净省 ≥4、严格胜题 ≥2、
去最大胜题后净省 ≥1；另要求 ≥2 题同时严格打败三对照，且双回放 24/24。任一不过即停。
四臂：

- **v21**：原 `research/v21` v21.6，`--cpu --time 10 --seed 20261225 --threads 1 --multi-temp`。
- **joint**：旧 `research/joint-grafts` 的 single 与 joint 两模式（旧 eval budget 750），逐题取较短。
- **disabled**：同一 v26 原型的 `allow_new=False`（h 只允许已属于 H∪V19）。
- **full**：同一原型允许两图以外的新 h。

`full` 每题的预算是 `time.process_time()` deadline；候选生成、可达性/无环检查、
`cg.schedule`、`cg.replay` 全部在 deadline 内。`v21` 用 `--cpu` 量
`RUSAGE_CHILDREN` user+system；`joint` 用 `process_time`。最终独立的
`src/verify.py` + BigInt 回放在封存后另计（不是臂内搜索）。

## 5. dev 实测

输入 24 题：H 总分 **3,098**。四臂均 24/24 Python + BigInt 双回放，均无非法程序。

| 臂 | 总分 | 相对 H | 严格改善题 | 总 CPU s | 最长 CPU/题 |
|---|---:|---:|---:|---:|---:|
| v21 | 3,096 | −2 | 2（0426 138→137；0335 179→178） | 240.084 | 10.006 |
| joint | 3,098 | 0 | 0 | 0.140 | 0.012 |
| disabled | 3,098 | 0 | 0 | 1.509 | 0.132 |
| **full** | **3,098** | **0** | **0** | **22.150** | **2.236** |

- `full` 的真实候选枚举花了 1,194,627 个 **完整图候选**（`disabled` 21,204 个）；
  其中 `size_wins=0`、`schedule_fails=0`、`replay_fails=0`、`accepted=0`。
  也就是说：没有候选通过“整图严格变小”这一关，调度失败不是本次失败点。
  `full` 搜索在约 0.92 s/题时已穷尽枚举，未虚报用完 10 s；同预算上限下不补跑。
- 三对照上的 gate 全失败：full 对 v21 净省 **−2**（严格胜 0，去最大胜题后 −2）；
  对 joint / disabled 均 0（严格胜 0，去最大胜题后 0）；同时打败三对照的题 **0**；
  full 对 H 的净省 0。**dev gate 未通过 → 不运行 check。**
- 附带的 v21 两处 dev 改善（0426、0335，共 2 步）是常规优化器结果，未并入
  新候选，也不改变本轮失败判定。

逐题（`id | H | V19 | v21 | joint | disabled | full | v21CPU | fullCPU`；完整 CPU 与
program/input 哈希、rewrites=[] 在 [dev-ledger.json](dev-ledger.json)）：

| id | H | V19 | v21 | joint | disabled | full | v21 CPU | full CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| scored_0042 | 166 | 175 | 166 | 166 | 166 | 166 | 10.0049 | 1.4266 |
| scored_0313 | 171 | 177 | 171 | 171 | 171 | 171 | 10.0035 | 1.1179 |
| scored_0478 | 81 | 87 | 81 | 81 | 81 | 81 | 10.0027 | 0.2051 |
| scored_0953 | 177 | 187 | 177 | 177 | 177 | 177 | 10.0036 | 1.8236 |
| scored_0350 | 55 | 60 | 55 | 55 | 55 | 55 | 10.0024 | 0.059 |
| scored_0702 | 212 | 217 | 212 | 212 | 212 | 212 | 10.0046 | 2.2363 |
| scored_0150 | 165 | 174 | 165 | 165 | 165 | 165 | 10.0046 | 1.0767 |
| scored_0689 | 178 | 187 | 178 | 178 | 178 | 178 | 10.003 | 1.2887 |
| scored_0838 | 135 | 144 | 135 | 135 | 135 | 135 | 10.0034 | 0.6166 |
| scored_0508 | 183 | 189 | 183 | 183 | 183 | 183 | 10.0049 | 1.4965 |
| scored_0747 | 144 | 157 | 144 | 144 | 144 | 144 | 10.0029 | 1.1618 |
| scored_0353 | 147 | 153 | 147 | 147 | 147 | 147 | 10.0063 | 0.7661 |
| scored_0964 | 187 | 201 | 187 | 187 | 187 | 187 | 10.0035 | 2.0714 |
| scored_0426 | 138 | 147 | 137 | 138 | 138 | 138 | 10.003 | 1.0656 |
| scored_0885 | 154 | 163 | 154 | 154 | 154 | 154 | 10.0029 | 1.3706 |
| scored_0335 | 179 | 185 | 178 | 179 | 179 | 179 | 10.003 | 1.9304 |
| scored_0985 | 107 | 117 | 107 | 107 | 107 | 107 | 10.0037 | 0.5723 |
| scored_0259 | 105 | 113 | 105 | 105 | 105 | 105 | 10.0027 | 0.4529 |
| scored_0657 | 91 | 93 | 91 | 91 | 91 | 91 | 10.0027 | 0.2874 |
| scored_0981 | 25 | 28 | 25 | 25 | 25 | 25 | 10.0025 | 0.0116 |
| scored_0220 | 103 | 117 | 103 | 103 | 103 | 103 | 10.0049 | 0.5064 |
| scored_0464 | 72 | 78 | 72 | 72 | 72 | 72 | 10.0031 | 0.198 |
| scored_0602 | 92 | 94 | 92 | 92 | 92 | 92 | 10.0027 | 0.3886 |
| scored_0095 | 31 | 33 | 31 | 31 | 31 | 31 | 10.0027 | 0.0198 |

## 6. 失败环节（具体）

1. **候选层**：在冻结的 24 题上，blocked-hub（x 的全部消费者共享新 h）与单值新配方两个
   阶段枚举了 1,194,627 个完整图候选，**0 个**成为严格更短的闭包（全部 ≥H 或成环）。
   `disabled` 的 21,204 个候选同样 0 个更短。因此不是“排程/回放拒绝”造成，也不是
   “找到但没排出来”：`size_wins=0`，无需 schedule。
2. **对照层**：full 对三个对照的严格胜题都是 0（门槛要求每对照 ≥2）；
   v21 反而在这批 dev 上省了 2 步。
3. **已排除的方向**：不继续调最小割（Zip 已做的 24 题 union 轴）；不扫种子、
   不调 shift-join、不放松寄存器、不跑千题。check 保持封存。

失败不是对假设的数学证明：只说明 **这份原型（局部 blocked-hub + 单值新 h 配方）** 在
这 24 题/这份预算下没有找到任何严格更短闭包。它限制了下一步：若还有后续，需要改变
候选生成（例如允许 h 由两个新值两步构成）或换新机制，而不是把同一枚举扩样。

## 7. 证据与复现

在 `competitions/santa-2026`：

```sh
python research/v26-blocked-hub/freeze.py
python research/v26-blocked-hub/blockers.py --phase dev
python -u research/v26-blocked-hub/run.py --phase dev
```

- 代码与冻结：[research/v26-blocked-hub/README.md](../../../research/v26-blocked-hub/README.md)、
  [freeze.py](../../../research/v26-blocked-hub/freeze.py)、[hub.py](../../../research/v26-blocked-hub/hub.py)、
  [run.py](../../../research/v26-blocked-hub/run.py)、[blockers.py](../../../research/v26-blocked-hub/blockers.py)
- 结果：[dev-summary.json](dev-summary.json)、[dev-ledger.json](dev-ledger.json)、
  [blockers-dev.json](blockers-dev.json)、[dev-metrics.csv](dev-metrics.csv)
- 双回放：`validation/{v21,joint,disabled,full}.{python,bigint}.json`（四臂各 24/24）
- 输入哈希：题面 `b0c70d84…0428`，H `2851f5b1…0968`，V19 `4bd4c2ce…0621`；
  四臂输出 SHA-256：v21 `fb516bc5…dfd8e`，joint/disabled/full 同为 `51a48b06…7728`
  （后三者全部等于 H）；freeze `4423c02f…bea0`。
