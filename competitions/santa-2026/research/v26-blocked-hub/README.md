# v26 blocked-hub · 一个外部新中间值能否解锁被阻塞的删除

2026-12-24，`research/santa-roadmap`。研究原型，默认求解器、`submissions/`、main 均未改。

## 唯一假设

从两份同题自产程序 `H = merged-v23-best-131390.csv`（131,393）与
`O = v19-full/v19.csv`（V19 从零，137,031）的值图之外，**合成一个新中间值 h**：
它一步可由剩余值构造，并被某个旧值的**所有直接使用者**同时用于新配方，使该旧值
及其不再需要的私有祖先可以被删除。新值构造、整图可达性/无环性检查、调度与回放
全部计入同一 CPU 预算。

这是对 Zip 包 `testcut` 负结果的唯一后续假设：在那 24 题上，两图原配方并集（有环
GILP 迭代）没有严格更短的闭包；更早的 `joint-grafts` 只拼接已有配方，`mixed-bridge`
只在两个独占分支之间找二跳桥，`v21` 是随机退火；`v24 union-exact` 固定并集宇宙、
不造新值，`v25 cone-surgery` 只覆盖 ≤3 个目标的独占锥和有限的 1–2 步 shortcut 池。
本原型的不同点是**按阻塞引用选局部子图**：以被多个 direct consumer 共享的旧值 x
为中心，把 x 的所有使用者同时放进局部子图，并要求它们共享同一个新 h。

## 算法（`hub.py`）

对每题 H 的值图 g（|S| = |program|；`cg.graph` 的 first-definition 值图，无重复值）：

1. **blocked hub**：对每个有 ≥2 个直接消费者的旧值 x，取 `B = S - {x} + starts`。
   每个消费者 c 若能从 B 直接导出（free），保留其 free 配方；否则枚举
   `H_c = {h ∉ U : ∃b∈B, c = op(h,b) 或 op(b,h)}`。对所有需要的 c 取交集，
   只留能从 B 一步构造的 h（`h = op(a,b), a,b∈B`）。把 h 与全部消费者的新配方
   接入原图，做整图 `cg.reachable`（可达且无环）、严格变短检查、原 no-spill
   `cg.schedule`、`cg.replay`。
2. **单 value 新配方**：对每个 v∈S，枚举一步新 h，使 v 有 `v = op(h,b)` 或
   `op(op(h,h))` 的最后一步分解；同样要求 h∈D(S) 且 h 不在两份输入的值集中。
3. **禁用新值对照**：代码完全相同，只是 `allow_new=False`，h 必须已属于两份输入
   值集 U（并仍有一步从 S 构造）。它是“同原型但禁用新值”的臂。

`h` 是 0/1 正常整数，必须 ≤L；所有 `reachable` 拒绝环/缺失值，
`schedule` 失败与 replay 失败分别计数；每候选的调度与回放都在 deadline 内。
搜索按固定结构序（先消费者多的 x，再数值升序），无随机种子、无参数搜索。

**阻塞统计**（`blockers.py`，先于 A/B）：对每个 H 中值统计 outdegree 与多余引用
`Σ max(0,deg−1)`；对每个 H/O 配方不同的共享 v，直接 graft O[v] 及 O-only 祖先闭包，
看整图是否有环/是否更短，并统计 graft 后仍需保留的旧祖先（被外部引用阻塞的旧节点）
和这些祖先在 graft 图中的外部直接消费者。

## 冻结样本与门槛

`freeze.py` 从**此前任何已记录结构实验都没有抽取或排除过**的余池取：1000 题减去
v22 排除表/dev/holdout、v23 signal、v23 gap200、Zip testcut 的 dev 24 + prior 12。
余池 384（independent 27 / bands 42 / compact 315）。按
`SHA-256("santa-v26-blocked-hub-v1|" + id)` 分层排序取前 24 为 dev（8/8/8），
再 24 为 check（8/8/8）；**check 未解锁未运行**。所有 1000 题都参加过更早的
v21 全量 pass，所以这里“未使用”仅指未进入已记录的结构实验样本，不能称全新数据集。

预注册门槛（`freeze.json.gate`）：每臂每题给 10 CPU 秒上限（硬 12），dev 上对
v21 / 旧 joint-grafts / 禁新值 三个对照**各自**要求净省 ≥4、严格胜题 ≥2、
去最大胜题后净省 ≥1；同时要求 ≥2 题同时严格打败三个对照，且双回放 24/24。
任何一项不过即停，不跑复核、不扩样、不扫种子。

四臂：
| 臂 | 定义 |
|---|---|
| `v21` | 原 `research/v21` v21.6，`--cpu --time 10 --seed 20261225 --threads 1 --multi-temp` |
| `joint` | 旧 `research/joint-grafts` 的 single 与 joint 两个模式（旧 eval budget 750），逐题取较短 |
| `disabled` | v26 原型 `allow_new=False` |
| `full` | v26 原型完整（允许两份输入值集以外的新 h） |

## 复现

在 `competitions/santa-2026`：

```sh
python research/v26-blocked-hub/freeze.py
python research/v26-blocked-hub/blockers.py --phase dev
python -u research/v26-blocked-hub/run.py --phase dev
# 只有 dev gate 通过才可运行：
# python research/v26-blocked-hub/run.py --phase check
```

`run.py` 拒绝覆盖已有 `summary.json` 的封装阶段；每臂输出、Python/BigInt 回执、
逐题 ledger 和 gate 结果写到 `experiments/v26-blocked-hub/<phase>/`（不入 Git）。
`dev` 结果：**gate 失败，check 未运行**。详见
[`docs/reports/v26-blocked-hub/report.md`](../../docs/reports/v26-blocked-hub/report.md)。

## 产物

- `freeze.py` / `freeze.json`：冻结池、dev/check 列表、输入哈希与门槛。
- `hub.py`：两阶段新中间值原型（也提供 `blocker_stats`）。
- `blockers.py`：先于 A/B 的阻塞引用统计。
- `run.py`：四臂同预算 runner、双回放、gate 判定与逐题 ledger。
- `dev_puzzles.csv` / `check_puzzles.csv`：冻结子集题面。
