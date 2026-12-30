# v24 union-exact：多父 value-set 并集宇宙上的精确值集搜索（8 题，未找到严格改进）

2026-12-24，`research/santa-roadmap` worktree，`v24-union-exact`。全部为本地研究：
**没有**提交 Kaggle，没有改 `src/`、`main`、默认版本、`submissions/latest.json`，
没有 commit/push。

## 0. 结论

- 求解器：`scipy.optimize.milp`（HiGHS，scipy 1.17.1，单线程）。模型沿用
  `research/v23-next/exactset/exact_proto.py` 的 `x_v / z_d / ℓ_v` 最小闭合值集 MILP，
  但 universe 改成**多父并集**：`U = S ∪ 同题归档 value set（每轮 1 个 variant）`，
  U 内**所有**派生都允许（不限父程序用过的边），这就是“两父 DAG recombination”的搜索空间。
- **没有找到 `|S'| < |S|` 的严格更短程序**。没有生成新候选 CSV；`submissions/latest.json` 未动；
  没有新的“改进后双回放”可做（见 §5 的等长替代程序双回放）。
- **core（U = S）**：5 道高 gap 题 `scored_0729 / 0610 / 0771 / 0257 / 0979` 的 MILP 最优
  全部 = `|S|`（290/278/269/197/179，13–42 s），没有可删的值。
- **union 第一轮**（U = S ∪ 与 S Jaccard 最高的 1 个归档 variant）8 题：
  - **5 题证明 optimal = |S|**：`scored_0610` 278（56 s，2341 nodes）、
    `scored_0771` 269（221 s，2041 nodes）、`scored_0979` 179（134 s，1461 nodes）、
    `scored_0484` 133（80 s，1004 nodes）、`scored_0023` 165（79 s，9299 nodes，低负载重跑）。
    这 5 题 U 的规模 214–303，`nx 205–297`，`nz 623–921`。
  - **3 题超时且没有 incumbent**（HiGHS `primal_status is None`）：
    `scored_0729`（U=329, nz=1067；300 s + 低负载 300 s 均超时）、
    `scored_0257`（U=226, nz=748；300 s + heuristic 240 s + 低负载 300 s 均超时）、
    `scored_0294`（U=224, nz=746；300 s + 低负载重跑 1048 s 仍超时）。
    **超时的题不能声称 optimal**，只报告规模与时间。
  - `scored_0979`、`scored_0484`、`scored_0023` 的 union MILP 最优解是**等长但值集不同**的新程序
    （分别替换 3 / 3 / 7 个值，见 §4.4），已抽出并通过 `cone_graph`/`common` 检查，且三题过双回放。
- 模型正确性：合成自测（2 个从 4→2 的 case，含 union-specific case）通过；
  5 个 core + 8 个 union 模型全部通过 **warm 可行性校验**（baseline 程序的 first-definition
  派生代回化简后的模型：约束/边界 0 违反，objective=|S|）；0979 core 与 0979/0484/0023 union
  的等长程序都通过 `check_program`，其中后三者另过 `src/verify.py` + BigInt replay。
- 机器负载剧烈波动（load avg 6 → 200+，见 §4.3），时间都是共享机器上的 wall-clock 量级，
  不代表独立机器性能；`status=optimal` 的 objective/bound 是确定的。

## 1. 输入与口径

| 项 | 路径 | SHA-256 | 说明 |
|---|---|---|---|
| 题面 | `data/puzzles.csv` | `b0c70d849eca…` | 1,000 题 |
| baseline | `experiments/v23-next/merged-v23-best-131426.csv` | `ea27541981df…` | 1,000 题 131,426 步，双回放 1000/1000（v23 report） |
| 归档 variant 池 | `experiments/v23-next/variants/variants.jsonl` | `f38d354eeb0e…` | 6,934 条 value set / 990 题（variants agent 从 500 个归档 CSV + 旧 JSONL 汇总） |
| 排序参照 | `/tmp/frontier/frontier_ledger.csv` | `a3e5a51ec426…` | **只**用于按 gap 选高 gap 题，不作为求解输入 |

- **baseline 口径**：任务消息（04:10）写当前最佳 131,427；04:11 lead 合并出
  `merged-v23-best-131426.csv`（并入 signal 的 `scored_0606` 156→155），我们采用 131,426。
  04:42 / 04:52 lead 又产出 `merged-v23-best-131420.csv` 与 `merged-v23-best-131410.csv`
  （**文件名为 131410，但 `*.python.json` / `*.bigint.json` 和按长度重算都是 131,415**，
  SHA `0ecde72835d3…`）。逐题比较后，我们这 8 题里只有 `scored_0023` 从 165 变 164，
  其余 7 题程序**逐字节相同**；本报告仍按 131,426 口径，`scored_0023` 的结果也只对 131,426 的
  S 有效（新 baseline 下没有重跑）。
- 8 题都是“高 gap”题：`gap = len(program) − frontier.steps`（公开 frontier 只做排序参照），
  依次为 31/29/28/26/24/19/19/17。当前候选都满足 `len(program) = |S|`、无重复定义，
  所以「少一个值」等价于「少一步指令」。
- 选择的 variant 是 `variants.jsonl` 中该题**与 S 的 Jaccard 最高**的那一条（“最接近的两父”），
  所以 union 只是小幅扩 U（+7…+64 个值）；索引按 `variants.jsonl` 中该 id 的记录顺序（0 起）。

## 2. 模型

### 2.1 universe 与派生

对题面 `q = (starts, targets, L, R)`，当前程序的不同非 start 输出值集合为 S。合法程序的值集
是**闭合**的：targets 在 `S∪starts` 中；每个 `v∈S` 有派生 `d=(v,op,a,b)`，`v=op(a,b)`，
a,b ∈ starts ∪ 更早定义的值，且无环。

本轮取

```
U = (S ∪ starts ∪ targets) ∪ V,   V = 一条归档 variant 的 value set（union 轮）
```

U 是若干闭合集的并，仍是闭合集（每个父集合内已有自己的派生），所以 baseline 的 S 在 U 中
仍然是合法闭合集。**对任意 U 枚举所有派生**：对 `a ≤ b ∈ U` 计算
`a+b, a*b, b−a, b//a（整除）`，只保留结果 `v ∈ U \ starts`、`v ≠ a,b`、`0<v≤L` 的。
不局限于父程序用过的边，因此可以出现「A 父的值 + B 父的派生」的 recombine。

### 2.2 MILP（与 exactset 相同的 `x/z/ℓ`，加 WLOG 化简）

变量：

- `x_v ∈ {0,1}`（`v∈U\starts`）：选值 v；
- `z_d ∈ {0,1}`：选派生 `d=(v,op,a,b)`；
- `ℓ_v ≥ 0`（连续）：拓扑层。

约束：

1. target `t`：`x_t = 1`；
2. 选中值 ⇔ 恰一条派生：`Σ_{d→v} z_d = x_v`（exactly-one；见下）；
3. `z_d ≤ x_v, z_d ≤ x_a, z_d ≤ x_b`（操作数为 start 时省略）；
4. 防环 big-M：`ℓ_v ≥ ℓ_a + 1 − M(1−z_d)`，b 同理；`M = |nonstart|+1`；
   若 v 有 free 派生则固定 `ℓ_v = 1`；
5. `min Σ_{v∈nonstart} x_v`。

**精确性的关键**：任一合法程序按「值首次出现顺序」给出可行解（x、z=首定义派生、ℓ=定义顺序）；
反过来任一整数解沿 ℓ 拓扑排序、每个选中值取一条 z=1 的派生，就能写出 `|S'|` 条指令的合法
value graph（再交给 48 寄存器 scheduler）。所以 `min Σx_v` 恰为 U 内的最少值数。

**WLOG 化简**（`build_model`，均不改变最优值）：

- **free 值**：若 v 存在只用 starts 的派生（如 `1 = s//s`），只保留其中一条、不设 z 变量、
  `ℓ_v=1`；这个派生永远可用，其他派生不会更好；
- **祖先剪枝**：从 targets 沿所有派生反向 BFS，只保留可达的值/派生（最小闭包中每个值都是某
  target 的祖先）；
- **forced 传播**（只固定、不删派生）：target 强制选；强制值若剩**唯一**派生则强制其操作数；
  用 bounds 固定 `x=1`（唯一派生时 `z=1`）——注意**没有**因为“操作数都 forced”而删掉其他
  派生（那样可能破坏无环性，见 §6）；
- **exactly-one**：`Σz = x_v`。任一闭包都可以为每个选中值只留一条“首定义”派生，故 WLOG；
  它消掉 z 的对称性并收紧 LP。
- `--strict-bound` 可选加 `Σx ≤ |S|−1`，用于“是否存在严格改进”的 feasibility 探测（见 §4.3）。

### 2.3 抽程序与验证

- 从 MILP 解取 `sel = {v: x_v > 0.5}`；每个值取 `z>0.5` 的派生（free 值用固定的 start-only 派生）；
  用 `cg.reachable` 修剪到 target 祖先，按 ℓ 层序作 order，交给
  `src/algorithms/cone_graph.py::schedule`（48-register no-spill）；多种 order/随机派生去重再试；
- **fallback**：`cone_graph.schedule` 在长程序上即使对原始派生图也会失败（0979 core 的原始
  first-def 图用 level/topo 序都排不出 48 寄存器，但原程序确实存在）；失败后用生产版
  `src/algorithms/schedule.py::schedule`（多种 DFS/list 序 + pressure 目标）+
  `schedule_local.py::schedule_local`（局部搜索）对同一 DAG 找调度。两者只当作候选生成器，
  最终仍必须过下面检查；
- 接受条件：`cone_graph.replay`（值域/寄存器/target）、`algorithms.common.replay`、值集
  == MILP selection、targets 覆盖（`check_program`），结果里 `checks.ok=true` 才记 `result=ok`。
- `proved_no_strict_improvement=true` 只在 `status=optimal 且 objective ≥ |S|` 时置位
  （或 `--strict-bound` 证明 infeasible）。
- `--self-test`：2 个合成 case：`core_drops_redundant_values`（4→2）、
  `union_two_parents_combine`（core 3；U=S∪alt 后 2，演示 union 新机制）；结果
  `experiments/v24-union-exact/self-test.json`，`ok: true`。

### 2.4 warm 可行性校验

`validate_warm.py` 把 baseline 程序的 first-definition 派生代回**化简后**的模型：

- x：`S` 的值取 1，U 中新增值取 0（union 时）；z：baseline 的派生（free 值走固定的 start-only 派生）；
  ℓ：程序定义顺序（free 固定 1）；
- 结果：**5 个 core 模型 + 8 个 union 模型全部 0 边界违反、0 约束违反，objective=|S|**
  （`experiments/v24-union-exact/warm-*.json`）。

这说明化简没有把 baseline 可行点剪掉，且 U 中若 MILP 给出 < |S| 的解，就是真正的候选改进。

## 3. union 的 U 构造（候选数、规模）

`survey_unions.py` 先对每题的归档 variant 及其两两并集算规模（`experiments/v24-union-exact/survey.json`；
`--max-union 420` 只列 U≤420 的组合），第一轮实际用的 plan 是
`experiments/v24-union-exact/plan-union-round1.json`：**Jaccard 最高的单个 variant**。

| id | \|S\| | gap | variant idx | \|V\| | Jaccard(S,V) | \|U\| | 新增值 | nx | nz | rows | free | forced |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `scored_0729` | 290 | 31 | 7 | 292 | 0.780 | 329 | 37 | 327 | 1067 | 6043 | 1 | 69 |
| `scored_0610` | 278 | 29 | 0 | 279 | 0.954 | 287 | 7 | 285 | 845 | 4856 | 2 | 77 |
| `scored_0771` | 269 | 28 | 6 | 270 | 0.815 | 303 | 28 | 297 | 921 | 5194 | 6 | 74 |
| `scored_0257` | 197 | 26 | 5 | 198 | 0.763 | 226 | 27 | 224 | 748 | 4247 | 1 | 70 |
| `scored_0979` | 179 | 24 | 5 | 180 | 0.751 | 210 | 26 | 205 | 623 | 3551 | 4 | 69 |
| `scored_0484` | 133 | 19 | 5 | 134 | 0.804 | 152 | 15 | 148 | 421 | 2436 | 4 | 56 |
| `scored_0023` | 165 | 19 | 4 | 166 | 0.591 | 214 | 43 | 208 | 682 | 3848 | 1 | 54 |
| `scored_0294` | 156 | 17 | 3 | 159 | 0.432 | 224 | 64 | 220 | 746 | 4198 | 5 | 56 |

（`新增值 = |U \ (S∪starts∪targets)|`；`nx = |nonstart 剪枝后|`；`nz` = 化简后的 z 变量数。）

- 所有 variant 的 `values_sha256` 与选择规则见 `survey.json` 的 `singles` 与 plan 的 `note`；
  variant 池从 500 个归档 CSV 汇总，具体来源和语义见 `docs/reports/v23-next/variants.md`。
- 之所以选“最接近的 variant”：U 小、MILP 才可能解完；低 Jaccard（0.07–0.13）的 variant
  并集会到 500+ 值 / nz 2300+，本轮没有解（§6）。
- survey 里也给了两两并集规模（如 0729 三对 385–396，nz 1323–1362；0257 前几对 263–287），
  本轮没跑 pair。

## 4. 结果

### 4.1 core（U = S，逐题）

`probe-core-*.json`；`status=optimal` 即 HiGHS 证明该 U 内最优。`extract` 列说明“等长程序是否能
重排出来”（不影响 optimal 数值；见 §4.4 的调度问题）。

| id | targets | \|S\| | \|U\| | nx | nz | rows | free | forced | 最优 | nodes | solve s | 抽程序 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `scored_0729` | 32 | 290 | 292 | 290 | 878 | 5042 | 1 | 87 | **290** | 461 | 28.4 | optimal_no_program（`cone_graph.schedule` 失败） |
| `scored_0610` | 31 | 278 | 280 | 278 | 821 | 4724 | 2 | 79 | **278** | 1083 | 42.1 | optimal_no_program |
| `scored_0771` | 30 | 269 | 275 | 269 | 767 | 4382 | 6 | 84 | **269** | 376 | 22.7 | optimal_no_program |
| `scored_0257` | 29 | 197 | 199 | 197 | 591 | 3418 | 1 | 76 | **197** | 1025 | 27.4 | optimal_no_program |
| `scored_0979` | 28 | 179 | 184 | 179 | 489 | 2847 | 3 | 76 | **179** | 390 | 13.4 | **ok**（179 步等长，checks ok；生产调度器 fallback） |

5 题 core 全部 `optimal = |S|`，`proved_no_strict_improvement=true`。
`scored_0979` 的 `probe-core-0979-60s.json` 是最早一次（60 s 预算、旧抽取，`extract_failed`）；
`probe-core-scored_0979.json` 是加入调度 fallback 后的重跑（13.4 s，`ok`，179 步）。

### 4.2 union 第一轮（U = S ∪ 最接近 variant）

| id | \|S\| | 最优 | nodes | solve s | status | result |
|---|---:|---:|---:|---:|---|---|
| `scored_0729` | 290 | — | — | 300.0（r1） / 300.0（低负载重跑） | time_limit ×2，无 incumbent | no_feasible_solution |
| `scored_0610` | 278 | **278** | 2341 | 56.1 | optimal | optimal_no_program |
| `scored_0771` | 269 | **269** | 2041 | 220.9 | optimal | optimal_no_program |
| `scored_0257` | 197 | — | — | 300.0（r1）/ 240.0（heur=1.0）/ 300.0（低负载） | time_limit ×3，无 incumbent | no_feasible_solution |
| `scored_0979` | 179 | **179** | 1461 | 133.6 | optimal | **ok**（等长替代集，3 add/3 remove） |
| `scored_0484` | 133 | **133** | 1004 | 79.9 | optimal | **ok**（等长替代集，3 add/3 remove） |
| `scored_0023` | 165 | **165** | 9299 | 78.9 | optimal | **ok**（等长替代集，7 add/7 remove；低负载重跑） |
| `scored_0294` | 156 | — | — | 300.0（r1） / 1048.2（低负载重跑，仍超时） | time_limit，无 incumbent | no_feasible_solution |

**已证明 optimal 的 5 个 union 宇宙里都没有严格更短程序**（最优 = |S|）：
`∪(S_0610, V0)`、`∪(S_0771, V6)`、`∪(S_0979, V5)`、`∪(S_0484, V5)`、`∪(S_0023, V4)`；
再加上 5 个 core 宇宙（U=S）也全部 optimal=|S|。
所有 8 题都没有得到 `|S'| < |S|` 的解，故没有新候选 CSV。

### 4.3 超时、规模与负载（如实记录）

- 时间线：04:10 开始；04:20–04:46 第一轮 8 题 union（当时 load avg 180–270，10 核机器上
  lead 的 pass2 + gap2 共 16 个 v21 进程在跑）；04:54–05:25 低负载（load 6–14）重跑 4 个超时题
  （`union-r1c-*`，baseline 仍 131,426）。
- 0729 union（U=329, nx=327, nz=1067, rows=6043）：**两次 300 s 都 `time_limit` 且
  `primal_status is None`（连 |S| 的可行点都没找到）**，`mip_dual_bound=None`、`nodes=None`
  （HiGHS/scipy 在无 incumbent 时未返回可用的界）。
- 0257 union（U=226, nz=748）：r1 300 s 超时；`--mip-heuristic-effort 1.0` 240 s 超时；
  低负载 300 s 超时——均无 incumbent。
- 0023 union（U=214, nz=682）：r1 300 s 超时；低负载重跑 **optimal 165 = |S|**（78.9 s，9299 nodes，
  且抽出了等长替代值集，见 §4.4）。
- 0294 union（U=224, nz=746）：r1 300 s 超时；低负载重跑仍 `time_limit`，而且 **wall 跑了
  1048.2 s（`--time-limit 300` 被超过 3 倍多）**——HiGHS 在两次时间检查之间/资源饥饿下超时，
  仍无 incumbent（`primal_status is None`）；这行时间按实际 wall 记录。
- 低负载重跑结果：0023 解出（optimal 165）；0729 / 0257 / 0294 仍超时。
- **没有跑** `--strict-bound`（Σx ≤ |S|−1）的正式结果：标准 min 模型在这 3 题上连 |S| 的
  incumbent 都没找到，先做 strict feasibility 并不能绕开“找不到整数可行点/证不了下界”的困难；
  该开关已实现并注释（`--strict-bound`），本轮没有产出可报告的 strict 结论。
- **没有跑** pair union（两两 variant）与低 Jaccard 大 U：survey 里 0729 pair U=385–396 /
  nz 1323–1362，低 Jaccard 单 variant 的 U≈545 / nz≈2360，按本轮单题 300 s 的规模判断解不动，
  未占用时间。
- 负载：load avg 从 04:20 的 ~200 降到 04:58 的 ~6。同一 0729 union 在 load≈200 与 load≈6
  都 300 s 超时，说明它不是纯负载问题；0610/0771/0979/0484 的 56–221 s 是在高负载下测的，
  低负载会更快；0023 则是在低负载下才 79 s 解出（高负载 300 s 超时）。**timing 只能看数量级**；
  `status=optimal` 的 objective/bound 不受影响。

### 4.4 等长但值集不同的程序（“recombination” 的副产品）

`scored_0979`、`scored_0484`、`scored_0023` 的 union MILP 证明最优=179/133/165 之后，
HiGHS 给的最优解是
**与 S 等长、但值集不同**的闭包（`mip_selected_equals_S=false`），抽程序并通过了
`check_program` 和双回放：

| id | 长度 | 新增值 | 去掉值 |
|---|---:|---|---|
| `scored_0979` | 179 | 11646468, 8679475762727, 780381265239468（3） | 15732, 24047, 1086060500（3） |
| `scored_0484` | 133 | 223712, 154853844, 257432350426（3） | 1089, 10657, 1497952552291082（3） |
| `scored_0023` | 165 | 1390153, 1219426651, 1219426682, 1219432448, 4015545427, 903083133142, 955896883960（7） | 13330, 3002003, 109367765338, 524353473260, 524355952640, 846529712076, 909031396270（7） |

- 程序：`experiments/v24-union-exact/alt-equal-programs.csv`；题目子集
  `experiments/v24-union-exact/alt-equal-puzzles.csv`。
- 双回放：`src/verify.py` → 3/3，score **477**，max_steps 179，sha
  `b3db4e52266f…`；`node research/joint-search/replay.cjs` → 3/3，同 score/sha；
  `verify-alt.python.json` / `replay-alt.bigint.json`。baseline 同 3 题子集也是 477
  （`verify-alt-baseline.python.json`，sha `52ea44123af7…`），所以这是**等长替代**，不是改进。
- 意义：union 机制确实能“重组”出另一套等长值集（3/3/7 个值互换）；能否沿这个新值集再
  union 出更短（迭代 walk）本轮没做（§6）。

## 5. 验证汇总

- 合成自测 `--self-test` → `ok: true`（2 case，见 §2.3）；
- warm 校验：5 core + 8 union 模型全部 `ok: true`（0 违反，objective=|S|；15 个
  `warm-*.json`，其中 `warm-core-0729/0979.json` 是早期重名重复）；
- 等长抽取：0979 core（179 步）、0979/0484/0023 union alt 的 `check_program` → `ok: true`
  （`cone_graph.replay` + `common.replay` + 值集 + targets）；另 alt 三题过 `src/verify.py` 与
  BigInt replay（§4.4，3/3，477，sha 一致）。long-program core（0729/0610/0771/0257）的
  等长程序抽取失败（`cone_graph.schedule` 排不出；未再花时间做调度搜索），
  不影响 `optimal=|S|` 的数值结论；
- **没有严格改进 → 没有新的改进候选 CSV，也没有对 1,000 题全量或提交做任何操作**；
  `submissions/latest.json` 未改。baseline 的 1,000/1,000 双回放证据来自 v23 report。
- 没有跑 `tests/`、没有改 `src/`，所以没有新增单元测试要求。

## 6. 限制

1. **optimal 只对给定的 U 成立**。U 是按“最接近 1 个 variant”启发式选的；pair union、
   低 Jaccard 大 U、其他 variant 都没穷举。0 改进是负结果，不是整题已最优。
2. **3 题超时**（0729/0257/0294 的第一轮与低负载重跑；0023 低负载解出），没有
   dual bound / node 数（scipy 在无 incumbent 时返回 `mip_dual_bound=None`），
   不能声称这些 U 里没有更小闭包；0294 的低负载重跑还出现了 1048 s wall 超时超限。
3. MILP 的 big-M 层约束 LP 松弛很弱（LP 最优只有 ~75–77，见早先探测），
   大 U 下 HiGHS 的 primal heuristic 找不到 |S| 的平凡可行点；`scipy.optimize.milp`
   没有 warm start / mip_start，无法把 baseline 程序作为初始解喂进去。
4. **抽取限制**：`cone_graph.schedule` 是单一贪心 list scheduler，长程序上即使原始
   first-def 图也会失败（0979 core，level/topo/排序序都不行，但原程序存在）；生产版
   `algorithms.schedule` + `schedule_local` 作为 fallback 对 0979 core、0979/0484/0023 union
   alt 成功，但对 0610/0771 union 的 MILP 最优解仍没抽出程序（`optimal_no_program`）。
   这是调度/抽取问题，不是 optimal 数值问题；也不影响“没有 <|S| 解”的结论。
5. 没有用寄存器感知搜索（MILP 不建模 48 寄存器、不搜索调度）；抽取只用现成 scheduler。
6. 只选 8 道高 gap 题（按公开 frontier steps 排序），不是随机/holdout，不能外推 1,000 题。
7. baseline 用 131,426；任务窗口内 lead 又合并出 131,415（文件 `…131410.csv`）。
   8 题中仅 `scored_0023` 变了（165→164），其 union 结果只对旧 131,426 口径有效；
   其余 7 题逐字节相同。
8. 计时是共享机器 wall-clock，load 6–270 波动；`status=optimal` 的 objective 可复现，
   时间只量级参考。`--mip-heuristic-effort 1.0` 只试过 0257（240 s，仍超时）。
9. 没有做迭代 union walk（用 alt 等长值集继续 union）、pair union、strict-bound 正式结果，
   这些是后续可做的方向。

## 7. 复现

```bash
cd competitions/santa-2026
# 自测
python research/v24-union-exact/union_exact.py --self-test \
  --out experiments/v24-union-exact/self-test.json
# survey（只建模）与 round-1 plan
python research/v24-union-exact/survey_unions.py \
  --ids scored_0729,scored_0610,scored_0771,scored_0257,scored_0979,scored_0484,scored_0023,scored_0294 \
  --pairs --max-union 420 --out experiments/v24-union-exact/survey.json \
  --plan-out experiments/v24-union-exact/plan-suggestions.json
# core（5 题）
for pid in scored_0729 scored_0610 scored_0771 scored_0257 scored_0979; do
  python research/v24-union-exact/union_exact.py --ids $pid --stage core \
    --time-limit 180 --out experiments/v24-union-exact/probe-core-${pid}.json
done
# union round 1（8 题）
for pid in scored_0729 scored_0610 scored_0771 scored_0257 scored_0979 scored_0484 scored_0023 scored_0294; do
  python research/v24-union-exact/union_exact.py --ids $pid --stage union \
    --plan experiments/v24-union-exact/plan-union-round1.json --time-limit 300 \
    --out experiments/v24-union-exact/union-r1-${pid}.json
done
# 低负载重跑超时题（r1c）
for pid in scored_0729 scored_0257 scored_0294 scored_0023; do
  python research/v24-union-exact/union_exact.py --ids $pid --stage union \
    --plan experiments/v24-union-exact/plan-union-round1.json --time-limit 300 \
    --out experiments/v24-union-exact/union-r1c-${pid}-lowload.json
done
# warm 校验、汇总 ledger
python research/v24-union-exact/validate_warm.py --id scored_0729 --stage core
python research/v24-union-exact/validate_warm.py --id scored_0729 --stage union \
  --plan experiments/v24-union-exact/plan-union-round1.json
python research/v24-union-exact/summarize_results.py
# alt 等长程序子集双回放
python src/verify.py experiments/v24-union-exact/alt-equal-puzzles.csv \
  experiments/v24-union-exact/alt-equal-programs.csv
node research/joint-search/replay.cjs experiments/v24-union-exact/alt-equal-puzzles.csv \
  experiments/v24-union-exact/alt-equal-programs.csv
```

## 8. 文件索引

- 脚本/说明：`research/v24-union-exact/{union_exact.py,survey_unions.py,validate_warm.py,summarize_results.py,README.md}`
- 计划：`experiments/v24-union-exact/{plan-union-round1.json,plan-suggestions.json,survey.json}`
- 结果：`experiments/v24-union-exact/probe-core-*.json`（5）、`union-r1-*.json`（8）、
  `union-r1b-scored_0257-heur1.json`（heuristic effort 重试）、`union-r1c-*-lowload.json`（4）、
  `ledger.csv`、`summary.json`、`self-test.json`、`warm-*.json`（15）
- 等长替代：`experiments/v24-union-exact/alt-equal-{puzzles,programs,baseline}.csv`、
  `verify-alt.python.json`、`replay-alt.bigint.json`、`verify-alt-baseline.python.json`
- 报告：`docs/reports/v24-union-exact.md`
