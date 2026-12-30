# v30 union-topK：更宽的多父 union-exact，dev 无胜（主臂 12/12 超时）

2026-12-25，`research/santa-roadmap` worktree。baseline **131,362**
（`experiments/v28-v21-pass/out.csv`，SHA `b6087bf0…8221`）。未改 main/latest/默认，未推送。

## 假设与协议

v24 曾对 8 道高 gap 题用 `S ∪ 一个 archive variant` 做最小闭包 MILP（5 题 optimal=|S|，
3 题 timeout），没有严格改进。本轮唯一扩展：**把 U 从 1 个 archive 值集扩为 top-K 个**，
按与 S 的 Jaccard 从高到低依次加，直到 |U| ≤ 300（每题实际 K=3–6、|U|=231–295）。
U 内仍允许**全部**现有派生（不是新值搜索），用 v24 的同一 `build_model`/HiGHS 求解，
`strict_bound=|S|−1`；对照 arm 是 v24 同款的最近单 variant（`k1-union`）。
每臂每题 **30 s wall** 的 MILP 时间上限（`hard CPU 36 s`）。

- 新冻结：从剩余 304 题（v22 exclusions/dev/holdout、v23 signal/gap200、testcut、v26/v29
  dev/check 之后）按「当前长度 − 公开 frontier 步数」gaps 降序，前 12 = dev、后 12 = check
  （tie SHA-256）；**check 未运行**。`research/v30-union-topk/freeze.json`
  （SHA `7757134c…0cb7`），dev SHA `dea9e4fe…d9ee`。
- 输入 131,362 与 v24 的 union_exact.py 均逐题真实 replay；U 只来自我们此前的 archive
  value sets（`experiments/v23-next/variants/variants.jsonl`），公开 frontier 只作选题排序。

## dev 结果（12 题，baseline 总分 1,905）

| arm | 总分 | 严格改善 | 状态分布（题目数） | CPU 合计 | 最大 CPU |
|---|---:|---:|---|---:|---:|
| k1-union 对照 | 1,905 | 0 | **infeasible 11**，time_limit 1 | 171.67 s | 29.85 s |
| topk-union 完整 | 1,905 | 0 | time_limit/no_feasible_solution **12** | 370.56 s | 31.70 s |

- `k1-union` 的 11/12 证明 **在该 U 内不存在 |S′|<|S| 的闭包**；`scored_0083` 30 s 超时。
- `topk-union` 12 题全部 30 s 超时、`no feasible solution`（连等长可行 incumbent 也没找到）；
  nx 226–292、nz 779–1123，模型显著大于对照。**这不是“topK 也不行”的证明，只是
  在 30 s/题 的预算下无法求解**；不得把它当阴性证据扩大结论。
- gate：`net_saved_topk_vs_k1=0`、
  `strict_wins=0`、`after_removing_largest=0`、`net_saved_vs_baseline=0`；
  `all_valid=true`（两 arm 均 12/12 Python+BigInt 双回放）、`budget_ok=true`。
  **pass=false → check 不运行**，不把 timeout 伪装成 0 胜的确认。

## 失败环节与判断

1. **不是候选证明**：K1 对照 11 题 proved infeasible 说明这些 U 里没有严格闭包；
   topK 的 12 题都没有在预算内解出（`status=time_limit`, `objective=None`）。
2. **是求解瓶颈**：top-K 扩大后 nx/nz 都升高一档；HiGHS 连可行解都没有找到。
   下一步若继续 union 方向，需要模型缩减/更强求解器（例如限制可改值的局部窗、
   分解或 warm-start），而不是继续加时间/扩大样本。
3. 本轮时间预算下没有产生新候选；当前仍为 131,362，距 <131,000 差 362。
   v30 的 check 保持封存。

## 复现与证据

```sh
cd competitions/santa-2026
python research/v30-union-topk/freeze.py
python -u research/v30-union-topk/run.py --phase dev
```

- 代码：`research/v30-union-topk/{freeze.py,union_topk.py,run.py}`；冻结与题面在
  `research/v30-union-topk/freeze.json`、`dev_puzzles.csv`。
- 结果：[dev-summary.json](dev-summary.json)、[dev-ledger.json](dev-ledger.json)；
  双回放 `validation/{k1-union,topk-union}.{python,bigint}.json`。
- 输入哈希：题面 `b0c70d84…0428`，H `b6087bf0…8221`；两 arm 输出均等于 baseline，
  SHA `9f82a115…6b9f`。
