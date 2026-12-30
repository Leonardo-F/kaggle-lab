# v23-next exactset：局部精确值集 MILP 原型（5 道 dev 题，未找到严格改进）

2026-12-24，`research/santa-roadmap` 工作树，`v23-next/exactset`。全部是本地研究，
**没有**提交 Kaggle、没有改 `src/` / `main` / 默认版本 / `submissions/latest.json`，
没有 commit/push。

## 0. 结论

- 求解器：`scipy.optimize.milp`（HiGHS，scipy 1.17.1）；本机没有 ortools / z3 / pulp / cvxpy。
- 在 5 道 dev 题的 131,503 候选 value set S 上（S = 当前程序的不同非初始值，|S| = len(program)）：
  - **core**（U = S）：最优 = |S|（5/5）。当前 S 内没有可删的值，也不存在只用 S 的更小闭合集。
  - **pool**（U = S ∪ top-12 一步相关候选）：最优也 = |S|（5/5）。
    在 `U = S ∪ C_12` 内没有严格更小的闭合值集。
  - 更大的池（`scored_0515`）：K=16/24/32 都证明最优 26（3.1 s / 41.7 s / 56.1 s）；
    早先高负载时同一 K=32 曾 120 s 超时（见 §4.2）。
- **没有找到可兑现的严格更短程序**；没有生成新候选 CSV，也没有需要新回放的改进程序；
  `submissions/latest.json` 未改。
- 合成自测（2 个 4→2 的小题）证明模型在存在改进时确实能找到、抽出并回放合法程序。
- 时间（单线程 wall-clock；主机 load 高时测量，见 §4.2/§6）：主表 5 题 core 0.005–1.945 s、
  pool K=12 0.034–13.667 s，5 题总 wall 约 37 s；`scored_0515` 的 K=16/24/32 为
  3.1/41.7/56.1 s。

## 1. 输入与口径

- 环境：Python 3.13.2、numpy 2.4.3、scipy 1.17.1；`scipy.optimize.milp`（HiGHS）可用。
  **没有** ortools / z3 / pulp / cvxpy。MILP 用 scipy 默认配置（单线程，无 warm start）。
- 题面：`data/puzzles.csv`，SHA-256
  `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`（1,000 题）。
- 基线：`experiments/v22-roadmap/merged-v22-best-131503.csv`，SHA-256
  `4f26d15472938ba191d9becbc1358301de21dcf990c0e70e4dd0ae9c918e7a0a`；
  1,000 题 131,503 步（v22 报告：Python+BigInt 双回放 1,000/1,000，最长 290）。
  本轮只把它当**输入值集**，没有与 `submissions/latest.json` 的 131,590 混算。
- dev 题：从 `research/v22-roadmap/dev_puzzles.csv` 的 24 题里按 `len(program)` 升序取 5 题：
  `scored_0887`(3)、`scored_0515`(26)、`scored_0065`(34)、`scored_0989`(81)、
  `scored_0723`(90)。5 题合计 **234 步**（= `dev5` 子集 verify 的 score）。
- 在这 5 题上 `len(program) == |S|` 且 `baseline_duplicate_defs = 0`（结果 JSON 的
  `baseline_duplicate_defs`）；前期抽查也未见死值（所有值都在目标的祖先锥中）。
  因此这里「少一个值」等价于「少一步指令」。

## 2. MILP 模型

题面 `q = (starts, targets, L, R)`；当前程序的不同非初始值集合为 S。合法程序必然满足
**值集闭合**：

- `targets ⊆ S ∪ starts`；
- 每个 `v ∈ S` 有一条 derivation `d = (v, op, a, b)`：a、b 是 start 或更早定义的值，
  `v = op(a,b)`，`0 < v ≤ L`；
- 这些 derivation 可拓扑排序（无环）。

给定 universe U（含 starts），模型如下。

变量（`v ∈ U\starts`，`d = (v, op, a, b)`）：

- `x_v ∈ {0,1}`：选择值 v；
- `z_d ∈ {0,1}`：选择 derivation d；
- `ℓ_v ∈ [0, |U|]`（连续）：层级。

约束：

1. 对 target `t ∈ targets ∩ (U\starts)`：`x_t = 1`（t 是 start 时自动满足）。
2. 对每个 `v ∈ U\starts`：`x_v ≤ Σ_{d→v} z_d`（选了值就必须有 derivation）。
3. 对每个 `d=(v,op,a,b)`：`z_d ≤ x_v`，`z_d ≤ x_a`（a 非 start 时），`z_d ≤ x_b`。
4. 防环（big-M，`M = |U|+1`）：`ℓ_v ≥ ℓ_a + 1 − M(1−z_d)`，对 b 同样；start 的 `ℓ = 0`。
5. 目标：`min Σ_{v∈U\starts} x_v`。

derivation 枚举：对所有 `a ≤ b ∈ U` 计算 `a+b, a*b, b−a, b//a`（`b%a == 0`；
`a == b` 时 `b//a = 1` 也在内），只保留结果 `v ∈ U\starts` 且 `v ≠ a, b` 的
（自环 derivation 永远不能作为 v 的首次定义），并要求 `0 < v ≤ L`。

**正确性**：任一可行整数解给出一组 derivation；沿 derivation 边 `ℓ` 严格递增，故无环；
按 `ℓ` 拓扑序把每个选中值用其 derivation 定义一次，就得到 `|S'|` 条指令的合法程序。
反过来，任一合法程序按「值首次出现顺序」给出可行解（x、z 取选中的值与 derivation，
`ℓ` 取其拓扑层）。因此 `min Σx_v` 恰为 U 内的最少值数 = 最少指令数。

**抽取**：`x > 0.5` 得 S'；每个 v 选一条 `z > 0.5` 的 derivation（优先操作数层最小）；
生成 `g[v] = (op, a, b)`；用 `src/algorithms/cone_graph.py` 的 `schedule(q, g, order)`
（48 寄存器 no-spill 调度，order 按 ℓ）排出真程序；再 `cone_graph.replay`、
`common.replay`，并核对值集与目标。只有 `result: "ok"` 的结果才会被接受。

## 3. 邻域（universe）定义

- **core**：`U = S ∪ starts`。只允许删 S 里的值、不许引入新值，求精确最小闭合集
  （等价问题的下界 / sanity check）。
- **pool**：`U = S ∪ starts ∪ C_K`，`C_K` 是下面评分的前 K 个一步候选：
  - `V0 := S ∪ starts`；
  - `C0 := { c ∉ V0 : 0<c≤L，c 是 V0 中一对值的 1 步结果 }`；
  - 对 `c ∈ C0`：
    - `t_hits(c)` = `(target t, x ∈ V0)` 对的数量，其中 t 可由 `{c,x}` 一步得到
      （**排除 x = t 的自环**：否则 c=1 会因 `t = 1*t` 虚假命中每个 target）；
    - `s_hits(c)` = `(v ∈ S, x ∈ V0)` 对的数量，其中 v 可由 `{c,x}` 一步得到
      （同样排除 x = v）；
    - `d0(c)` = c 从 V0 的一步 derivation 数；
    - `score(c) = 100*t_hits + 2*s_hits + d0`。
  - 按 `score` 降序、`t_hits` 降序、数值升序取前 K 个进入 U。

K=12 为主配置；K=16/24/32 作为规模与时间探测。

## 4. 结果

### 4.1 主表（修正评分后；core + pool K=12）

结果：`experiments/v23-next/exactset/proto-results.json`（一次跑完 5 题，总 wall 37.0 s，
user 31.3 s）。`objective` 是 MILP 的最小值集大小；`status=optimal` 表示 HiGHS 证明了该 U
内最优。**所有行 `improved=false`**；`result=ok` 表示抽出的等长程序通过了 replay/值集/
targets 检查。

| id | \|S\| | targets | core 最优 (s) | pool K=12 最优 (s) | C0 → 入池 | pool 模型 nx/nz/rows |
|---|---:|---:|---:|---:|---:|---:|
| `scored_0887` | 3 | 1 | 3 (0.005) | 3 (0.034) | 6 → 6 | 9 / 78 / 352 |
| `scored_0515` | 26 | 10 | 26 (0.655) | 26 (1.851) | 1095 → 12 | 38 / 167 / 823 |
| `scored_0065` | 34 | 12 | 34 (0.633) | 34 (8.657) | 1492 → 12 | 46 / 168 / 867 |
| `scored_0989` | 81 | 12 | 81 (1.011) | 81 (7.577) | 8717 → 12 | 93 / 280 / 1458 |
| `scored_0723` | 90 | 31 | 90 (1.945) | 90 (13.667) | 11329 → 12 | 102 / 358 / 1901 |

- 5 题合计：`Σ|S| = 234`，core 与 pool 都**没有** `|S'| < |S|` 的可行解（`total_saved = 0`）。
- `pool K=12` 的额外信息：`scored_0515` root node 就证明（nodes=1）；`scored_0065` 4027
  nodes；`scored_0989` 469 nodes；`scored_0723` 4162 nodes。0887 的 C0 只有 6 个候选，
  所以 K=12 实际是「全部 6 个候选」。
- core 的 5 个最优都等于 |S|：当前 S 对「只用自身 derivation」是**不可约**的。
- 注意：`scored_0887` 的 C0 只有 6 个值；其余 4 题 C0 在 1,095–11,329 之间，入池的 12 个
  是评分最高的 top-12，不是 C0 全部。

### 4.2 更大 K 的探测（`scored_0515`）

`research/v23-next/exactset/pool_k_probe.py` → `experiments/v23-next/exactset/pool-k-probe-0515.json`：

| K | 入池 | nx / nz / rows | 最优 | nodes | solve s | 结果 |
|---:|---:|---:|---:|---:|---:|---|
| 16 | 16 | 42 / 197 / 977 | 26 | 439 | 3.06 | optimal，无改进 |
| 24 | 24 | 50 / 303 / 1501 | 26 | 15133 | 41.66 | optimal，无改进 |
| 32 | 32 | 58 / 388 / 1918 | 26 | 17397 | 56.14 | optimal，无改进 |

- 三档都 `objective = 26 = |S|`、`improved=false`。
- 早先（机器 load 很高时）同一题 K=32、120 s 预算的 inline 探测曾 `time_limit`：
  obj 39、bound 25；load 降下来后同一配置 56 s 证到 optimal 26。说明高负载下的
  `time_limit` 不代表问题本身不可解；也提醒 timing 只能看数量级。
- `scored_0065` 只跑了 K=12（主表 8.657 s，4027 nodes）；K≥24 未跑。
  0989/0723 未跑 K>12（时间成本过高）。

### 4.3 评分修正（自环）与 pilot 记录

第一次 pilot（`experiments/v23-next/exactset/smoke-0887.json`、
`smoke-0515-0065.json`）的 `t_hits` 没有排除 `x = t`：c=1 可以 `t = 1*t` 命中全部
target，top-K 被 c=1 及自环候选占位。修正后 c=1 不再进 top-K（例如 scored_0515 的
top-12 从 `[1, 722672, 14, ...]` 变成 `[722672, 14, 40, ...]`），并重跑了主表；
**两版结论相同（无改进）**。pilot（旧评分）细节：

- 0515 K=24 → time_limit 30 s，obj 28，bound 25；0065 K=24 → 30 s 无可行解。
- 旧评分下 `scored_0065` K=12 → 18.1 s optimal 34，K=16 → 30.3 s optimal 34；
  `scored_0989` K=12 → 23.7 s optimal 81；`scored_0723` K=12 → 53.0 s optimal 90。
- 旧评分的 core 结果（`scored_0515` 26 @1.179 s、`scored_0065` 34 @1.026 s、
  `scored_0887` 3 @0.002 s）与评分无关，仍有效。

### 4.4 合成自测（证明模型能发现改进）

`python research/v23-next/exactset/exact_proto.py --self-test`（结果 `self-test.json`，
`ok: true`）：

| case | 输入 S | core | pool | 输出程序 |
|---|---|---:|---:|---|
| `core_drops_redundant_values` | {4,5,6,10}（start 2,3；target 10） | 2 | 2 | `[["+",0,1,0],["+",0,0,0]]` |
| `pool_adds_new_value_to_reduce` | {5,6,10,11}（start 2,3；target 11） | 3 | 2 | `[["*",1,1,1],["+",0,1,0]]` |

- case 1：当前 S={4,5,6,10}，但 `5=2+3, 10=5+5` 是 2 值闭合；core 找到 2。
- case 2：core 只用 S 最少 3 值（{5,6,11}）；加入一步候选 `9=3*3` 后 `11=9+2`
  → 2 值。说明 pool 的候选生成 + 模型确实能利用新值，而不只是删死值。
- 两个输出程序都通过 `cone_graph.replay` 与 `common.replay`，值集/目标核对通过。

## 5. 合法性与回放

- 5 题基线子集 `experiments/v23-next/exactset/dev5-{puzzles,baseline}.csv`：
  - `python src/verify.py`：5/5，score **234**，max_steps 90，SHA-256 `0fa282…5772`；
  - `node research/joint-search/replay.cjs`：5/5，同 score/sha，simulator sha `af0229…ad08`。
- 没有严格改进 → 没有生成新候选 CSV，没有新的改进回放；`submissions/latest.json` 未动。
- 当 objective=|S| 时抽出的等长程序也都通过 `check_program`（`cone_graph.replay`、
  `common.replay`、值集、targets），见结果 JSON `result: "ok"`。
- 没有跑 1,000 题全量：本轮只是 5 题原型；基线 1,000/1,000 的双回放证据来自 v22 报告。

## 6. 限制

1. 只测 5 道 dev 题（按长度最小选），不是随机样本、也不是 holdout，不能外推。
   它们来自 131,503 的深度优化候选，局部已经很紧。
2. 「最优」只对给定 U 成立：core 的 U=S；pool 的 U=S∪C_K，而 C_K 由
   t_hits/s_hits/d0 启发式排名取 top-K。不在 C_K 的候选（例如需要 2 个新值链式
   出现、或对 target/S 没有直接一步命中的桥值）没被搜索；K 变大会使 MILP 迅速变慢。
3. big-M 层级约束的 LP 松弛很弱：主表 K=12 为 0.03–13.7 s，`scored_0515` 的 K=24 是
   41.7 s、K=32 是 56.1 s（nodes 1.5–1.7 万）。高负载时同一 K=24/32 的 wall 会膨胀到
   100 s+ 甚至 120 s 超时。HiGHS 在旧评分 pilot 的 K≥24 时一度找不到 |S| 的平凡可行解；
   scipy 接口没有 warm start，不能给 |S| 的初始可行解。
4. 计时是共享机器上的单线程 wall-clock；采样时整机 load 很高（按 lead 要求暂停过重
   CPU 运行）。同一配置重跑时间会波动；但 `status=optimal` 的 objective/bound 是确定的。
5. 不是整题 CP-SAT；不做寄存器感知搜索（只用 `cone_graph.schedule` 的 48 槽无溢出
   调度；schedule 失败只记录，不搜索重算调度）。本轮没有 schedule 失败。
6. 没有和 v21 的其他移动（2-helper、remat、crossover 等）做对照；只证明这个精确邻域
   内没有更短。0 改进是**负结果**，不是说整题已最优。

## 7. 复现

```bash
cd competitions/santa-2026
# 合成自测（秒级）
python research/v23-next/exactset/exact_proto.py --self-test \
  --out experiments/v23-next/exactset/self-test.json
# 主表：5 题，core + pool K=12，90 s/阶段（实际总 wall 37 s）
python research/v23-next/exactset/exact_proto.py \
  --ids scored_0887,scored_0515,scored_0065,scored_0989,scored_0723 \
  --stage core,pool --pool-size 12 --time-limit 90 \
  --out experiments/v23-next/exactset/proto-results.json \
  --subset-puzzles experiments/v23-next/exactset/dev5-puzzles.csv
# 更大 K 的规模探测（0515；K=16/24/32，120 s/档）
python research/v23-next/exactset/pool_k_probe.py --id scored_0515 \
  --ks 16,24,32 --time-limit 120 \
  --out experiments/v23-next/exactset/pool-k-probe-0515.json
# 5 题基线双回放
python src/verify.py experiments/v23-next/exactset/dev5-puzzles.csv \
  experiments/v23-next/exactset/dev5-baseline.csv
node research/joint-search/replay.cjs experiments/v23-next/exactset/dev5-puzzles.csv \
  experiments/v23-next/exactset/dev5-baseline.csv
```

## 8. 文件索引

- 脚本：`research/v23-next/exactset/exact_proto.py`、`research/v23-next/exactset/pool_k_probe.py`
- 结果：`experiments/v23-next/exactset/proto-results.json`（主表）、
  `pool-k-probe-0515.json`（K=16/24/32）、`self-test.json`、
  `dev5-puzzles.csv`、`dev5-baseline.csv`、`dev5-baseline.{python,bigint}.json`、
  `smoke-0887.json`、`smoke-0515-0065.json`（旧评分 pilot）
- 输入：`data/puzzles.csv`、`experiments/v22-roadmap/merged-v22-best-131503.csv`、
  `research/v22-roadmap/dev_puzzles.csv`
- 报告：`docs/reports/v23-next/exactset.md`
