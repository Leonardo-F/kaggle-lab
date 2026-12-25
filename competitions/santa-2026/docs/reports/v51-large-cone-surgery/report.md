# v51 T>3 cone-surgery：16,599 个大目标锥两步筛 95 个 strict 命中，全部成环

2026-12-26，`research/santa-roadmap`，输入 v49 的 **131,155** 候选。探索方向：
v25 只做过 |T|≤3 的独占锥；本轮补上 **|T|>3** 的 target 集合。

## 结果（没有改善）

1. **直接一步 screen**：对全部 30,802 个 |T|>3 的 `desc` 组（全部 1,000 题），
   检查 T 中每个被删 target 是否有用 U0 一步重建的配方：**0 hit**。
2. **两步 screen**（v25 `screen_T`）：限制 4≤|T|≤12 且 |C(T)|≤60，共 **16,599**
   个候选 T。得到 **95 个 strict hit**（同一 (id,|T|,|C|) 去重后 92 个）：
   `two_step_cost < |C|`，看起来最多可省若干步。但调用 v25 `materialise` 时，
   **95/95 都是 `cyclic option dependency`**（选项要其它被删 target，形成依赖环）。
3. **acyclic 选项搜索**：对 92 个去重 hit 穷举/回溯（bitmask + memo）寻找
   依赖无环且并集成本 < |C| 的 option 选择，**92/92 no acyclic choice**。
4. **local shortcut MILP**：对这 92 个 T 建 v25 的 U0/C/P 模型
   （P 1–727，nx 6–488，nz 14–10,398，strict_bound=|C|−1，30 s/题），
   **92/92 status=infeasible，0 个严格更短**；总 solve 时间仅 24.1 s。
5. 没有生成新候选；未改 main/latest/默认，未推送。

**判断**：补上 |T|>3 的 cone-surgery 没有找到可实现的严格改进；strict screen 的
95 个“命中”全部在依赖环上失败，MILP 也证明这些 shortcut universe 内不存在
|S'|<|S| 的闭包。**限制**：两步 screen 只覆盖 4≤|T|≤12 且 |C|≤60；|T|>12 只做
了直接一步 screen，C>60 未做两步/MILP；结论不能外推到所有 T，但本方向不值得按原样扩样。

## 数据

- `direct_screen.log`：30,802 个 |T|>3 组，0 hit（4.4 s）。
- `twostep_screen.log`：16,599 个候选，95 个 STRICT HIT（~1,344 s）。
- `strict_screen_hits.json`：95 个 (id,|T|,|C|) 列表。
- `acyclic_search.log`：92 个唯一 hit，92 noacyclic（927.6 s）。
- `local_milp_results.json`：92 个 MILP 状态（全 infeasible），24.1 s。
