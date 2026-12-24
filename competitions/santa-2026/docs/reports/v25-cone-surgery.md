# v25 cone-surgery：coupled multi-output sub-cone surgery 原型（5 题 / 60 锥精确负结果）

2026-12-24，`research/santa-roadmap` worktree，`v25-cone-surgery`。全部为本地研究：
**没有**提交 Kaggle，没有改 `src/`、`main`、默认版本、`submissions/latest.json`，
没有 commit/push。

## 0. 结论

- **机制**：从 `merged-v23-best-131410.csv`（实际 131,415 步，SHA `0ecde728…`）出发，
  对同一题选 1–3 个 target 组成 `T`，删掉它们的**专属锥**
  `C(T) = {v ∈ S : desc(v) ⊆ T}`（`desc(v)` = 依赖 v 的 target 集合），在剩余
  `U0 = starts ∪ (S \ C(T))` 上重新推导 `T`；若重建新值数 `cost < |C(T)|` 即严格更短。
- **5 道最高 gap 题（0729 / 0610 / 0771 / 0218 / 0269；gap 31/29/28/28/28）上没有找到严格改进**：
  - **全量 1-step 屏幕**：25,923 个候选 T（1–3 target，全部可枚举），87 个命中且
    `direct_saving` 全是 **0**（`|C(T)| == |T_removed|` 的等长替换），**0 个严格改进**；
  - **2-step 屏幕**（R1 = U0 的一步结果作中间值）：543 个锥
    （143 single + 200 pair + 200 triple），**0 个严格改进**；pair/triple 全部
    `two_step_cost = None`，single 中 25 个 `cost = |C|`（saving 0）、118 个 None；
  - **local shortcut MILP**（`U0` 免费 + `C(T) ∪ P` 计数，`P` = 参与 C(T) 节点
    ≤2-step 派生的 R1 捷径池）：**60 个不同锥**（30 triple + 15 single + 15 pair）
    全部 `status=optimal`、`objective = |C(T)|` → 在这 60 个 shortcut universe 内
    **证明**没有 `|S'| < |S|` 的闭包；
  - **expanded atoms**（0729 top triple）：R1 捷径池扩到 92 → 1,301 → 16,066，MILP 仍
    `optimal = 22 = |C|`；
  - **v21.6 mini puzzle**（leaves 作 starts、T 作 targets）：10 个正式 case
    （5 triple + 5 single，25 s/个）+ 6 个 0729 额外探测，**0 个缩短**；
  - **self-test（合成 coupled pair）**：`T={36,12}` 的 3 值锥重建为 2 个值
    （5 → 4 步）——单目标手术都是 saving 0——并通过 `cone_graph.schedule`、
    `cone_graph.replay`、`common.replay`、`src/verify.py`、`replay.cjs`（同分同 SHA）。
- 整体 wall-clock 约 **33 分钟**（05:26–05:59，含机器负载波动；主要耗时：2-step 屏幕 282 s、local MILP 181 s、v21 mini 250 s + 140 s、atoms 14 s、其余建模/校验）。
- 因此**没有新候选 CSV**；`submissions/latest.json` 未动；没有对 1,000 题全量或提交做任何操作。
- 副产物：local MILP 在 0729 top triple 找到**等长（22）替代值集**（例如替换
  `{14993865, 18729417} → {3736473, 22465305}`）；`cone_graph.schedule` 三种 order 都排不出
  290 步（生产 scheduler 给 291 步），按约定 skip，不算候选（§4.5）。

## 1. 输入与口径

| 项 | 路径 | SHA-256 | 说明 |
|---|---|---|---|
| 题面 | `data/puzzles.csv` | `b0c70d849eca…` | 1,000 题 |
| baseline | `experiments/v23-next/merged-v23-best-131410.csv` | `0ecde72835d3…` | 1,000 题 131,415 步（文件名 131410，按长度重算 131,415），双回放 1000/1000 见 v23 报告 |
| 排序参照 | `/tmp/frontier/frontier_ledger.csv` | `a3e5a51ec426…` | **只**按 gap 选 5 道高 gap 题；不读其 program，不作为求解输入 |

- baseline 在这 5 题上满足 `len(program) == |S|`、**无重复值定义**、**无 dead value**
  （`cone-survey.json`: `dead=0, dup=0`），所以「少一个值」⇔「少一步指令」。
- 5 题均为「高 gap」题（`gap = |S| − frontier.steps`），按 gap 降序：

| id | frontier steps | gap | \|S\| | #targets | max \|C\| single / pair / triple |
|---|---:|---:|---:|---:|---|
| `scored_0729` | 259 | 31 | 290 | 32 | 7 / 14 / 22 |
| `scored_0610` | 249 | 29 | 278 | 31 | 7 / 14 / 21 |
| `scored_0771` | 241 | 28 | 269 | 30 | 7 / 14 / 21 |
| `scored_0218` | 262 | 28 | 290 | 32 | 7 / 14 / 20 |
| `scored_0269` | 257 | 28 | 285 | 32 | 7 / 14 / 20 |

## 2. 定义：专属锥与重建代价

对 baseline 程序 `p`，`cone_graph.graph(q, p)` 给出 first-definition 值图 `g`（`v → (op, a, b)`），
`S = set(g)`。对 target `t`，`anc(t)` 是沿 `g` 反向可达的全部值（含 `t` 本身）；
对 `v ∈ S` 定义 `desc(v) = { t : v ∈ anc(t) }`。对目标子集 `T`（`|T| ≤ 3`）：

```
C(T) = { v ∈ S : desc(v) ⊆ T }            # 专属锥（exclusive cone）
U0   = starts ∪ (S \ C(T))                # 剩余值集
```

- **闭合性**：若 `v ∉ C(T)`，存在 `t ∉ T` 依赖 `v`；则 `v` 的每个祖先也依赖 `t`，也 ∉ C(T)。
  所以 `S \ C(T)`（从而 `U0`）是 closed 的，并且覆盖 `T` 之外的**所有** target。
- **重建代价**：把 `C(T)` 删掉后，`T` 中原本在 `C(T)` 里的 target 要重新加回（每个算 1 个新值）。
  设 `N` 是重建用到的新值集合（含被删 target），则
  `|S'| = |S| − |C(T)| + |N|`，**严格改进 ⇔ `|N| < |C(T)|`**。
- **耦合的含义**：`desc(v)` 大小为 2–3 的共享中间值把多个 target 绑在一起。单 target 锥一般
  只有 5–7 个值，pair 最多 14，triple 最多 22（含共享值）。联合重建 `T` 时新值可以在 target 之间
  共享；这与 v22 的「顺序窗口重写」和 v24 的「并集宇宙重组」是不同的邻域：这里**允许引入基线
  值集之外的新值**，但要求**净值数变少**。
- **选择规则**：
  - `T` 大小 1：所有 `C(T) ≠ ∅` 的 target（143 个）；
  - `T` 大小 2/3：按 `|C(T)|` 取每题 top-40（200 pair + 200 triple）；
  - 1-step 全量屏幕遍历**所有** 1–3 目标候选（25,923 个）。
  - 不依赖 frontier program；只把 gap 用作选题排序。

## 3. 四层搜索

### 3.1 全量 1-step direct screen（`screen_cones.py`）

对每个候选 `T`：`U0 = starts ∪ (S \ C(T))`；若每个被删 target `t` 都有**一条**操作数全在 `U0`
的派生，则 `S' = U0 ∪ (T \ U0)` 是 closed 的，`|S'| = |S| − |C| + |T_removed|`。
命中即 `direct_saving = |C| − |T_removed|`；`> 0` 才严格改进。

- 5 题共 25,923 个候选（0729 5,481；0610 4,950；0771 4,524；0218 5,487；0269 5,481），
  耗时 3.3 s。
- 命中 87 个（0729 7 / 0610 22 / 0771 0 / 0218 24 / 0269 34）；按 `|T|` 分 3:47 / 2:31 / 1:9。
- **87 个的 `direct_saving` 全是 0**：都是 `|C(T)| == |T_removed|`，也就是把 1–3 个 target
  换成另一条从 U0 一步得到的等长派生；没有 `|C| > |T_removed|` 的锥能被 1-step 重建。

### 3.2 2-step R1 屏幕（`screen_twostep.py`）

`R1 = { op(a,b) ∉ U0 : a,b ∈ U0 }`（543 个锥的 R1 规模 76,624–99,152）。对每个被删 target `t`，枚举选项：

- `∅`：`t` 能由 `U0` 一步派生；
- `{w}`，`w ∈ R1 ∪ removed`：`t = op(u, w)` 或 `op(w, u)`，`u ∈ U0`（含 `w=w` 自操作数）；
- `{w1, w2}`：`t = op(w1,w2)`，`w1,w2 ∈ R1 ∪ removed`。

然后对 `≤3` 个被删 target 求**最小并集** `|removed ∪ N|`（选项大小 ≤2，按 DFS + `O(|N|²)` 查询；
`minimal_options` 去掉被包含的选项）；`< |C|` 即严格命中。

- 测试 543 个锥：**143 single + 200 pair + 200 triple**（singles 全量；pair/triple top-40），
  用时 47.8 s + 94.7 s + 139.4 s（共享机器 wall-clock，load 很高）。
- **0 个严格命中**：
  - single：143 个中 25 个 `two_step_cost = |C|`（saving 0），118 个 `None`（没有任何 2-step 选项）；
  - pair：200 个全部 `None`；triple：200 个全部 `None`。
  - 也就是说：一旦 `|C| ≥ 4`，仅用「U0 的两位组合 + 一层 R1」的末步重建已经不存在。
- 设计上的边界：这一层只允许**每个被删 target 的最后一步**用 `≤2` 个 R1 值；中间的锥节点
  还没被 shortcut。下一层 MILP 补上这一点。

### 3.3 local shortcut MILP（`local_milp.py` + `scan_local*.py`）

universe `U = U0 ∪ C(T) ∪ P`；`P` 是「参与 C(T) 中任一 `c` 的 ≤2-step 派生（操作数在
`U0 ∪ R1`）的 R1 值」——即给锥节点准备的**捷径池**。模型沿用 v24 的
`x_v / z_d / ℓ_v`（`scipy.optimize.milp`，HiGHS，单线程，`mip_rel_gap=0`）：

- `x_v ∈ {0,1}`：只对 `v ∈ C(T) ∪ P`；`U0` 免费（已经存在，不计数）；
- `z_d`：`v = op(a,b)`，`a,b ∈ U` 任意两值（**不限** baseline 用过的边）；`Σ_{d→v} z_d = x_v`；
  `z_d ≤ x_v, z_d ≤ x_a, z_d ≤ x_b`；`ℓ` 防环 big-M；targets 强制 `x_t = 1`；
- `min Σ x_v`。`optimal = |C|` ⇔ 在这个 universe 内**没有严格改进**（且 baseline 的
  `C(T)` 派生是可行点，目标 ≤ |C|）。

结果（60 个**不同**锥；其中 30 个 top-6 来自 `local-scan-5.json`，30 个来自
`local-scan-sizes-5.json` 的 top-3 single / pair，15 个 triple 与前者重复已去重）：

- **60/60 `status = optimal`；60/60 `objective = |C(T)|` → 60 个 shortcut universe 内全部
  证明无严格改进**（`proved_no_strict_improvement=true`）。
- 覆盖 `|C|`：6（2）、7（13）、13（4）、14（11）、20（12）、21（17）、22（1）；共 30 triple + 15 single + 15 pair。
- 规模：`|P|` 1–326，`nz` 13–1,845，`rows` 最大 7,246；MILP **solve 总时间仅 13.5 s**，
  主要是建 pool 的 92.4 s（`layer1` 枚举 U0 的 pair）。
- 单次扫描耗时：`local-scan-5` 30 case 73.1 s；`local-scan-sizes-5` 45 case 107.8 s
  （含 15 个与前者重复的 triple）。
- 例：0729 top triple `|C|=22, |P|=92, nz=459` → `optimal 22`（0.26 s，nodes=1）。
- 附注：模型解出来的目标值 `= |C|` 与 baseline 可行解一致；对 0729 top triple 的等长最优解
  做了抽取（`gnew` 290 值、`reachable()` 通过），见 §4.5。

### 3.4 expanded atoms MILP（`local_atoms.py`，0729 top triple）

将 R1 值当 **atom**（每个 R1 值有一步 U0 派生，选中成本 1、不需要 `z`/`ℓ`），只给
`C(T)\R1` 建 `z`；同时把 shortcut 池 `P` **迭代扩张**：

```
P ← P ∪ { w ∈ R1 : op(w,x) 或 op(x,w) ∈ C ∪ P, x ∈ C ∪ P ∪ U0 }
```

0729 top triple（`|C|=22`；`|C\R1|=17`）：

| 轮 | P | atoms | need | nx | nz | status | objective | solve |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| P0（`local_milp.py`） | 92 | — | — | 111 | 459 | optimal | **22** | 0.26 s |
| expand 1 | 1,301 | 1,303 | 17 | 1,320 | 166 | optimal | **22** | 1.15 s |
| expand 2 | 16,066 | 16,068 | 17 | 16,085 | 166 | optimal | **22** | 4.61 s |

（expand 1/2 的 pool 构建 1.8 s / 4.3 s，建模 0.04 s / 0.37 s；expand 2 后把「`b in list`」
改成 set 成员查询，重跑得到同一 objective 与同一 replacement。）

- 即：捷径池从 92 扩到 16,066（几乎把「与 C∪P 值一步相配的 R1」都放进来了），最优仍 22。
- **等长替代（副产品，不是改进）**：MILP 的最优解常常换掉若干值：
  - P0：`+{3736473, 22465305} − {14993865, 18729417}`；
  - expand 1：`+{3787442, 18736453} − {14993865, 764650928917190292}`；
  - expand 2：`+{923, 3787442, 18729755} − {14993865, 18729417, 764650928917190292}`。
  三者都 `|S'| = 290` 等长。对 P0 的等长替代尝试排程序：`cone_graph.schedule` 的
  `baseline-order+new` / `topo` / `reverse-topo` 三个 order 全部 `None`；生产版
  `algorithms.schedule` 与 `schedule_local` 得到 **291** 步（不是 290）→ 按约定 skip，
  不作为候选（没有生成本地 CSV）。

### 3.5 v21.6 mini puzzle（`mini_surgery.py`）

把 `C(T)` 单独做成 mini puzzle：`starting_values = leaves`（`C(T)` 在 `U0` 中的直接叶子，7–22 个）、
`targets = T`、`value_limit = L`、`registers = 48`；input program = `C(T)` 按 baseline 定义序
重排寄存器（长度 = |C|）。跑 `experiments/v21-tools/v21_triwalk_pro --time 25 --multi-temp
--seed 20261224 --threads 1`；若输出 `out_len < |C|` 就是严格候选（之后仍需翻译回值图并
schedule/replay）。

- 正式 `mini-batch-5.json`：10 case（5 triple + 5 single），250.3 s，**0 个缩短**：
  - triple：0729 22→22，0610 21→21，0771 21→21，0218 20→20，0269 20→20；
  - single：5 题均 7→7。
- 额外探测（`mini-probe/extra-probes.json`，0729 single，20 s/个）：`starts + 8/16/28/36`
  （leaves 为 8，额外 start 为 U0 小值）均 7→7；leaves-only 30 s 7→7；0729 top triple
  leaves-only 30 s 22→22。共 6 个额外 run，**0 个缩短**。
- 小计 16 个 v21 mini run，0 个严格候选。

### 3.6 accept 路径 + 合成 self-test（`cone_surgery.py --self-test`）

因为 5 题上没有 strict hit，accept 路径用一个**合成 coupled 例**做端到端验证
（`experiments/v25-cone-surgery/self-test/`）：

- 题：`starts=[2,3]`，`targets=[4,9,36,12]`，`L=1000`，`R=48`；
  baseline（5 步）：`4=2+2, 9=3*3, 6=2*3, 36=6*6, 12=6+6`。
- `T={36,12}`：`C={6,36,12}`（`|C|=3`），`U0={2,3,4,9}`；2-step 屏幕给出
  `cost=2`（`36=4*9`, `12=4*3`；选项都是 `∅`）→ `saving=1`，**严格命中**。
- 两个 single 对照：`T={36}` → `C={36}`, `cost=1`；`T={12}` → `C={12}`, `cost=1`；
  都 `saving=0`（共享值 `6` 留在 U0）→ **只有联合 pair 手术才改善**，说明「coupled」有效。
- 物化：`g' = {4:(+,2,2), 9:(*,3,3), 36:(*,4,9), 12:(*,4,3)}`，`S'` 4 值（原 5）；
  `cone_graph.schedule`（order `baseline-order+new`）得 4 步程序；
  `cone_graph.replay` + `common.replay` 通过（`checks.ok=true`）。
- 子集 CSV 双回放：`src/verify.py` → `validated 1/1, score 4, max_steps 4,
  sha 8cab2057…`（baseline 同子集 5 步，sha f13b8293…）；
  `node research/joint-search/replay.cjs` → 同 `score 4`、同 `sha 8cab2057…`
  （simulator sha `af0229ad…`）；两边 `cross_checked_ok=true`。
- `self-test.json` 整体 `ok: true`。

## 4. 验证汇总

- 全量 1-step 屏幕：`screen-5-all.json`，25,923 candidates / 87 equal-length hits / 0 strict。
- 2-step 屏幕：`twostep-{singles-5-v2,pairs-5,triples-5}.json`，543 cones / 0 strict。
- local MILP：`local-scan-5.json`、`local-scan-sizes-5.json`，60 distinct cones / 60 optimal /
  60 `objective=|C|` / 0 strict。
- expanded atoms：`atoms-0729-tri-e1.json`、`atoms-0729-tri-e2.json`，`optimal=22`。
- mini v21：`mini-batch-5.json`（10 cases）+ `mini-probe/extra-probes.json`（6 cases），0 improved。
- self-test：`self-test/self-test.json`（`ok: true`）、`self-test/verify-improved.python.json`、
  `self-test/replay-improved.bigint.json`、baseline 对应两份。
- **没有对 5 题的 1,000 题全量或提交做任何操作**；没有新候选 CSV；`submissions/latest.json` 未改。
- 没有跑 `tests/`（未改 `src/`）；没有跑 `git commit/push`。

## 5. 限制

1. **只测了 5 道高 gap 题**（按公开 frontier 的 steps 排序），不是随机/holdout，不能外推 1,000 题；
   负结果是「在这 5 题、这些邻域里没找到更短」，不是「这 5 题已最优」。
2. **2-step 屏幕**只允许每个被删 target 的**末步**用 ≤2 个 R1 值（或另一个被删 target）；
   pair/triple 只扫 top-40（共 200 + 200，不是全部 4,975 pair / 14,000 triple）。
3. **local shortcut MILP 的 `optimal=|C|` 只对该 universe 成立**：`U0` 免费 + `C(T) ∪ P`，
   其中 `P` 是「与 C(T) 节点 ≤2-step 相关」的 R1 值（92–326 个），**不是全部 85k R1**；
   也不含 `R2` 及更深的新中间值，以及不在 `C(T) ∪ P` 内的新值。所以不能从 60 个
   `optimal` 推出该题不存在别的重建。
4. **expanded atoms** 只做了 0729 一个 triple（P 扩到 16,066）；其余锥没做扩张。
5. **v21 mini puzzle** 的 starts 只给了 `C(T)` 的 leaves（7–22 个），不是整个 U0；leaves 之外的
   U0 值在 mini 题里不可用（真实问题里可用）。25 s/个的预算也很短；所以「0 improved」不是
   「leaves 下不可改善」的证明。
6. **调度**：`cone_graph.schedule` 是单一 greedy list scheduler，长程序上可能失败
   （v24 也记录了）。0729 的等长替代值集 `cg.schedule` 3 个 order 都排不出 290 步；
   生产 scheduler fallback 给 291 步，没找到 290 步调度 → 按任务约定 skip。没有做更广的
   寄存器感知搜索。
7. **只做单向 surgery**：没有做「先做等长替换（87 个 direct hit / 等长 alt），在新 value set
   上再 cone surgery」的迭代 walk；也没做多轮 union。
8. **计时**：共享机器 load 很高（load avg 曾 150+），wall-clock 只量级参考；`status=optimal`
   与 objective 是可复现的。MILP 用 `scipy.optimize.milp`（HiGHS 1.17.1，单线程）。
9. 没有跑 warm 可行性校验（v24 有）；本模型 `optimal=|C|` 本身就与 baseline 的
   `C(T)` 派生（目标 ≤|C|）一致，且 0729 的等长解做了抽取/`reachable` 检查；
   其余 59 个 case 只报告 MILP 数值与 selected 计数（没有引 `z` 抽取程序）。
10. frontier ledger 只用来排序；没有用公开 program 作输入。没有提交 Kaggle。

## 6. 复现

```bash
cd competitions/santa-2026
# 0) 锥结构 + 全量 1-step 屏幕（5 题，~4 s）
python research/v25-cone-surgery/analyze_cones.py \
  --ids scored_0729,scored_0610,scored_0771,scored_0218,scored_0269 \
  --out experiments/v25-cone-surgery/cone-survey.json
python research/v25-cone-surgery/screen_cones.py \
  --ids scored_0729,scored_0610,scored_0771,scored_0218,scored_0269 \
  --top-n 6000 --out experiments/v25-cone-surgery/screen-5-all.json
# 1) 2-step 屏幕（singles 全量；pairs/triples top-40）
python research/v25-cone-surgery/screen_twostep.py --stage singles \
  --out experiments/v25-cone-surgery/twostep-singles-5-v2.json
python research/v25-cone-surgery/screen_twostep.py --stage pairs --top-per-size 40 \
  --out experiments/v25-cone-surgery/twostep-pairs-5.json
python research/v25-cone-surgery/screen_twostep.py --stage triples --top-per-size 40 \
  --out experiments/v25-cone-surgery/twostep-triples-5.json
# 2) local shortcut MILP（top-6 → 30 cases；最佳 3 single/pair → 30 new cases）
python research/v25-cone-surgery/scan_local.py --top 6 --time-limit 30 \
  --out experiments/v25-cone-surgery/local-scan-5.json
python research/v25-cone-surgery/scan_local_sizes.py --per-size 3 --time-limit 30 \
  --out experiments/v25-cone-surgery/local-scan-sizes-5.json
# 3) expanded atoms（0729 top triple）
python research/v25-cone-surgery/local_atoms.py --id scored_0729 \
  --T 193103735206698863,241512523431645633,764650928919770520 \
  --expand 1 --time-limit 120 --out experiments/v25-cone-surgery/atoms-0729-tri-e1.json
python research/v25-cone-surgery/local_atoms.py --id scored_0729 \
  --T 193103735206698863,241512523431645633,764650928919770520 \
  --expand 2 --time-limit 120 --out experiments/v25-cone-surgery/atoms-0729-tri-e2.json
# 4) v21 mini puzzle（5 triple + 5 single，25 s each）
python research/v25-cone-surgery/mini_surgery.py --top 1 --singles 1 --time 25 \
  --out experiments/v25-cone-surgery/mini-batch-5.json
# 5) accept 路径 self-test（合成 coupled pair 5→4；含 verify.py + replay.cjs）
python research/v25-cone-surgery/cone_surgery.py --self-test
# 6) 汇总 → summary.json + ledger.csv
python research/v25-cone-surgery/summarize.py
```

## 7. 文件索引

- 脚本/说明：`research/v25-cone-surgery/{analyze_cones.py, screen_cones.py, screen_twostep.py,
  local_milp.py, scan_local.py, scan_local_sizes.py, local_atoms.py, mini_surgery.py,
  cone_surgery.py, summarize.py, README.md}`
- 结构：`experiments/v25-cone-surgery/{cone-survey.json, screen-5-all.json, screen-5.json}`
- 2-step：`twostep-singles-5{-v2}.json`, `twostep-pairs-5.json`, `twostep-triples-5.json`（+ logs）
- local MILP：`local-scan-5.json`, `local-scan-sizes-5.json`, `local-0729-tri.json`（single-case probe）
- atoms：`atoms-0729-tri-e1.json`, `atoms-0729-tri-e2.json`
- mini：`mini-batch-5.json`, `mini-runs/`（10 个 mini 输出）, `mini-probe/`（含 `extra-probes.json`）
- self-test：`experiments/v25-cone-surgery/self-test/{coupled-puzzles.csv, coupled-baseline.csv,
  coupled-improved.csv, self-test.json, verify-improved.python.json, verify-baseline.python.json,
  replay-improved.bigint.json, replay-baseline.bigint.json}`
- 汇总：`experiments/v25-cone-surgery/{summary.json, ledger.csv}`
- 报告：`docs/reports/v25-cone-surgery.md`
