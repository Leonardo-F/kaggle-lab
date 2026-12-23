# v24 union-exact

多父 value-set 并集宇宙上的精确「最小闭合值集」搜索（MILP，`scipy.optimize.milp` / HiGHS）。
沿用 `research/v23-next/exactset/exact_proto.py` 的 `x_v / z_d / ℓ_v` 模型，把 universe 从
单父 `U = S`（或 `S ∪ top-K` 一步候选）换成 **多父并集**:

```
U = (S_base ∪ starts) ∪ V_1 [∪ V_2 ...]
```

其中 `V_i` 是同题归档程序的 value set（来自
`experiments/v23-next/variants/variants.jsonl`，由 500 个归档 CSV 汇总而来）。
U 内**所有**派生（任意两个值的 + − × ÷ 结果）都允许，因此模型可以找到跨父的
recombination derivation，而不只是某一个父程序用过的边。

**结论（详细见 [报告](../../docs/reports/v24-union-exact.md)）**：8 道高 gap 题上
**没有找到 `|S'| < |S|` 的严格更短值集**。core（U=S）5 题全部 `optimal = |S|`；
union 第一轮 5 题 `optimal = |S|`（0610/0771/0979/0484/0023；0023 为低负载重跑），
另 3 题（0729/0257/0294）超时且无 incumbent。
0979 / 0484 / 0023 的 union MILP 找到**等长、不同值集**的最优解（分别替换 3/3/7 个值），
已抽出程序并过双回放（`alt-equal-*`，3 题 477 步）。
没有生成新候选 CSV，`submissions/latest.json` 未改。

## 入口

| 文件 | 作用 |
|---|---|
| `union_exact.py` | 主脚本：MILP 建模（含 WLOG 化简）、求解、抽取（`cone_graph.schedule` + 生产调度器 fallback）、自检、`--self-test` |
| `survey_unions.py` | 只做 planning：枚举单/双 variant 并集，算 `|U| / nx / nz / rows`，给 `plan-union-round1.json` 候选 |
| `validate_warm.py` | 把 baseline 程序的 first-definition 派生代回化简后的模型，验证约束/边界都满足、objective=|S|（模型的可行性 sanity check） |
| `summarize_results.py` | 汇总 `experiments/v24-union-exact/*.json` → `ledger.csv` + `summary.json` |

`experiments/v24-union-exact/plan-union-round1.json` 是实际使用的 union 计划：
每题取**与 S 的 Jaccard 最高**的 1 个归档 variant（“最接近的两父”）。

## 相对 exact_proto 的改动

1. U 可以是任意父 value set 并集（`resolve_plan_entry` + `--plan`），派生对任意 U 枚举。
2. **WLOG 化简**（`build_model`）：
   - free 值：若 v 有只用 starts 的派生，只保留它（固定 level=1，不再要 z 变量）；
   - 祖先剪枝：只保留能反向到达 target 的值；
   - forced 传播：target 强制选；强制值若只剩 1 条派生，则强制其 operands；
   - exactly-one：每个选中值恰选 1 条派生（`Σz = x_v`），消 z 对称。
3. 可选 `--strict-bound`：加 `Σx ≤ |S|−1` 做“是否有严格改进”的 feasibility 探测。
4. 抽取 fallback：`cone_graph.schedule` 在长程序上即使对原始派生图也会失败
   （scored_0979 core），所以失败后再用生产版 `algorithms.schedule` +
   `algorithms.schedule_local` 对同一 DAG 找 48-register 调度；最终仍以
   `cone_graph.replay` / `common.replay` / 值集 / target 检查为准。
5. 结果里记录 `proved_no_strict_improvement`、`mip_selected_values` 等诊断字段。

## 复现（在 `competitions/santa-2026/` 下）

```bash
# 合成自测（秒级；core 2-value + union 2-value 两个 case）
python research/v24-union-exact/union_exact.py --self-test \
  --out experiments/v24-union-exact/self-test.json

# 候选并集规模 survey（只建模，不求解）
python research/v24-union-exact/survey_unions.py \
  --ids scored_0729,scored_0610,scored_0771,scored_0257,scored_0979,scored_0484,scored_0023,scored_0294 \
  --pairs --max-union 420 --out experiments/v24-union-exact/survey.json \
  --plan-out experiments/v24-union-exact/plan-suggestions.json

# core：U = S（5 题；见报告表）
for pid in scored_0729 scored_0610 scored_0771 scored_0257 scored_0979; do
  python research/v24-union-exact/union_exact.py --ids $pid --stage core \
    --time-limit 180 --out experiments/v24-union-exact/probe-core-${pid}.json
done

# union 第一轮：U = S ∪ 最接近的归档 variant
for pid in scored_0729 scored_0610 scored_0771 scored_0257 scored_0979 scored_0484 scored_0023 scored_0294; do
  python research/v24-union-exact/union_exact.py --ids $pid --stage union \
    --plan experiments/v24-union-exact/plan-union-round1.json --time-limit 300 \
    --out experiments/v24-union-exact/union-r1-${pid}.json
done

# warm 可行性校验（baseline 程序 → MILP 可行点）
python research/v24-union-exact/validate_warm.py --id scored_0729 --stage core
python research/v24-union-exact/validate_warm.py --id scored_0729 --stage union \
  --plan experiments/v24-union-exact/plan-union-round1.json

# 汇总 ledger
python research/v24-union-exact/summarize_results.py

# 等长替代程序的子集双回放（2 题 312 步）
python src/verify.py experiments/v24-union-exact/alt-equal-puzzles.csv \
  experiments/v24-union-exact/alt-equal-programs.csv
node research/joint-search/replay.cjs experiments/v24-union-exact/alt-equal-puzzles.csv \
  experiments/v24-union-exact/alt-equal-programs.csv
```
