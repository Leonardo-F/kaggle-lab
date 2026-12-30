# Santa 2026 · 解法与实验进展

## 2026-12-27 · v83 操作数组合的共现频率，131,130 → 131,129

- [报告与接续](reports/v83-coupling/report.md)100 题新胜 0789，118 → 117。[千题 CSV](../submissions/joint-best-per-puzzle-score-131129.csv) 双回放通过。

## 2026-12-27 · v82 连通块删除和恢复，百题 10,455 步

- [报告与接续](reports/v82-isolate/report.md)4,094,486 次局部拆除，完整合法程序无严格改善。

## 2026-12-27 · v80 保护新操作数，仍为 131,130

- [报告与接续](reports/v80-pin/report.md)百题仅 0886 与对照同为 116 步，无独立净胜。

## 2026-12-27 · v81 小初值组 100 题对照，合计 10,455 步

- [报告与接续](reports/v81-small/report.md)开发和留出各 100，排除 v78 全部 200 题。每题 8 CPU 秒，零改善。

## 2026-12-27 · v79 新算式优先搜索，千题保持 131,130

- [报告与接续](reports/v79-pulse/report.md)100 题得 13,317，0886 与对照同为 116 步，等长未换。

## 2026-12-27 · v77 并行试验完成，换树后局部搜索无新增

- [报告与接续](reports/v77-migrate/report.md)100 题没有缩短。已归档的 v78 千题 131,130 保持不变。

## 2026-12-27 · v78 中等题新对照，131,131 → 131,130

- [报告与接续](reports/v78-fresh/report.md)100 题中 0886 省一步。[千题 CSV](../submissions/joint-best-per-puzzle-score-131130.csv) 双回放一致。

## 2026-12-27 · v76 私有树联合重建，保持 131,131

- [报告与接续](reports/v76-skeleton/report.md)百题共 834,920 次可达组合，均未突破原成本。

## 2026-12-27 · v75 逐步改接共享节点，千题保持 131,131

- [报告与接续](reports/v75-retire/report.md)删除旧值带来的收益被补算成本抵消，百题 0 胜。

## 2026-12-27 · v74 延后数对表重建，千题保持 131,131

- [报告与接续](reports/v74-rush/report.md)批量更新加快局部搜索，100 题没有严格缩短。

## 2026-12-27 · v74 研究程序导出回归检查

- [报告与接续](reports/v74-capture/report.md)修复底层已更新、外层可能漏收短解的条件，合成题双回放 5 → 4。

## 2026-12-27 · v73 按寄存器占用选取切点，千题 131,131

- [报告与接续](reports/v73-border/report.md)百题 3 次图变小，0 个完整程序缩短。

## 2026-12-27 · v72 封闭前段试验，保持 131,131

- [报告与接续](reports/v72-slice/report.md)0218 和 0450 各 4 次节点数下降均未排成合法短程序。

## 2026-12-27 · v71 受阻时补另一条推导，131,132 → 131,131

- [报告与接续](reports/v71-standard/report.md)长题 0370 从 270 降到 269，百题与对照打平，不扩样。

## 2026-12-27 · v71 固定分层 100 题，131,133 → 131,132

- [报告与接续](reports/v71-standard/report.md)对照在 0157 省一步，全千题 Python、BigInt 一致。

## 2026-12-27 · v70 三臂各 100 题，混合 131,134 → 131,133

- [报告与接续](reports/v70-hundred/report.md)对照、多轨迹、连续替换各省一步。新增 0812，[千题 CSV](../submissions/joint-best-per-puzzle-score-131133.csv) 双回放通过。

## 2026-12-27 · v69 多轨迹交换 131,135 → 131,134

- [报告与接续](reports/v69-rolling/report.md)在 0142 省一步，和 v68 对照获胜题目不同。

## 2026-12-27 · v68 短程序对照 131,136 → 131,135

- [报告与接续](reports/v68-short/report.md)在 0749 仅替换一个严格缩短的程序，全千题双回放通过。

## 2026-12-27 · v67 两条算式分摊新值，千题仍为 131,136

- [试验与接续](reports/v67-shared/report.md)3,980 组相交分支均未通过联合成本检查。

## 2026-12-27 · v66 暂停一个节点的推导，0787 等长不换

- [试验与接续](reports/v66-gate/report.md)在 0787 得 97 步，与已有记录相同，千题仍为 131,136。

## 2026-12-27 · v65 预编译算术关系，千题仍为 131,136

- [试验与接续](reports/v65-palette/report.md)32 题 3,361，已修正平方关系并重测，不扩样。

## 2026-12-27 · v64 分群保留等长解，千题仍为 131,136

- [试验与接续](reports/v64-islands/report.md)覆盖 28,003 次扰动，32 题无严格改善。

## 2026-12-27 · v63 两臂各有一题改善，131,138 → 131,136

- [32 题同预算试验](reports/v63-search/report.md)对照 0295、原型 0787 各省一步，未达扩样门槛。
  [千题 CSV](../submissions/joint-best-per-puzzle-score-131136.csv)已双回放，保留正式指针。

## 2026-12-27 · v62 暂时撤下目标再补回，仍为 131,138

- [恢复全部目标的对照](reports/v62-defer/report.md) 32 题 3,479，无严格缩短。接续时已从 v60 差分重放千题。

## 2026-12-27 · v61 多值同步交换，千题仍 131,138

- [32 题多值交换](reports/v61-compound/report.md) 3,479，未过对照 3,478，未跑留出。

## 2026-12-27 · v60 中等长度题对照 131,139 → 131,138

- [开发集对照](reports/v60-medium/report.md)在 0071 省 1 步，已通过千题双回放。定向删除原型 32 题 0 胜。

## 2026-12-27 · v59 两侧有序匹配，研究候选仍为 131,139

- [开发集与复现](reports/v59-meet/report.md)。83 次建表、1,446 次扫描未得到严格缩短，不扩留出。

## 2026-12-27 · v58 输入冻结与联合交换，实际起点 131,139

- [等长交换联合求值](reports/v58-exchange/report.md)开发集 24 题与 v21 同为 4,894，未达门槛，留出未跑。

- 从研究分支 v56 接续。v53、v54、v56 均已重做千题双回放，v57 已落盘的 250 题无更短项。
  [哈希、逐题来源、13 行差分恢复与对照分组](reports/v58-input/report.md)。

## 2026-12-27 · v56 第三个起点（从零 v19 → v21）：131,145 → 131,139

- 从零线 v19（137,031）作为 v21 起点 10 s pass（seed 20261266）：自身 134,117；
  与现任逐题取短 **5 题 −6**，研究候选 **131,139**（SHA `cb7b4aba…481a`，Python/BigInt 1,000/1,000）。
  报告 [v56-fstart-v19](reports/v56-fstart-v19/report.md)。未改 latest/main，未推送。

## 2026-12-27 · v54 换起点（F 线 r27 → v21）：131,151 → 131,145；v55 两父拼接 0 胜

- 以独立 F 线 r27（133,287）为 v21 起点跑 10 s pass（seed 20261262）：F 线自身 132,864；
  与现任逐题取短 **5 题 −6**，研究候选 **131,145**（SHA `a96add0a…61c6`，Python/BigInt 1,000/1,000）。
  报告 [v54-fstart](reports/v54-fstart/report.md)。
- v55 结构诊断：现任节点 44% 单目标独占、56% 被 ≥2 目标共享；与 F 线/从零线 9 份父本做两父锥替换拼接，
  8,006 对 **0 严格更短**。报告 [v55-backbone](reports/v55-backbone/report.md)。
- 未改 latest/main，未推送。

## 2026-12-27 · v53 时间缩放探针未过门槛；重调度开销为 0；副产物 131,151

- 前置测量：131,155 候选 1,000 题 **L−N 全为 0**（每个值恰算一次），纯重调度/寄存器分配不可能省步，
  收益只能来自更小的值集合闭包。
- 冻结 24 道长题（12 道 L>200、12 道 150<L≤200），v21.6 四臂 10 s / 60 s / 240 s×2 seed：
  省步 0 / 0 / 1 / 4，A240best=4（0.167 步/题）< 预注册门槛 6，**不扩样、不加时间**。
- 副产物：3 条合法更短程序（0530 157→155、0698 216→215、0742 179→178）并入得研究候选
  **131,151**（`experiments/v53-time-scaling/out.csv`，SHA `fd1540ae…30871`，Python/BigInt 1,000/1,000）。
  距 131,000 还有 151（严格低于需再省 152）。未改 latest/main，未推送。
- 报告 [v53-time-scaling](reports/v53-time-scaling/report.md)。

## 2026-12-26 · v52 再追加：多 term 共同因子 54 候选 0 胜

- 3–8 个共享同一因子的乘法叶子的 `+` 树，构造 `a*(p1+p2+...)`：54 候选，0 严格缩短。
  局部 e-graph 近似重写（同因子/新因子/多 term）均无胜；完整 saturation 尚未实现。
- 报告 [v52-algebraic-probe](reports/v52-algebraic-probe/report.md)。

## 2026-12-26 · v52 追加：新因子分配律 0 胜；v49 调度失败日志 544/128 题

- 允许新因子 nv=p±q: `+` 834、`-` 171 候选，0 严格缩短。
- v49 v21 1000 条日志: schedFail 544/128 题, winFail 42/7 题；无足够数量支撑调度新方向。
- 报告 [v52-algebraic-probe](reports/v52-algebraic-probe/report.md)。

## 2026-12-26 · v52 代数局部探针：分配律/因式分解 106 候选 0 胜

- 接 v51 后开始 e-graph 方向的最便宜一层：7,796 个共享因子的 `+/-` 节点中，
  106 个可改写为 `a*(p±q)`（nv 已有）；替换后 `reachable` 无 0 严格缩短。
  这是局部 probe，不是完整 e-graph 否定。
- 报告 [v52-algebraic-probe](reports/v52-algebraic-probe/report.md)。

## 2026-12-26 · 131,155 研究候选 CSV 入库并推送

- 应要求把 v49 的 `experiments/v49-v21-variants/out.csv` 原字节入库为
  `submissions/joint-best-per-puzzle-score-131155.csv`（1,000/1,000，
  SHA-256 `9cdd97c6…cd53`）；`submissions/latest.json` 仍指 131,590 未变。
- 同时推送 v51 large-cone-surgery 报告（无胜）与本次 CSV 提交。

## 2026-12-26 · v51 T>3 大 target cone-surgery：全部命中成环，0 胜

- 补上 v25 只测 |T|≤3 的缺口：全部 30,802 个 |T|>3 `desc` 组直接一步 screen 0 hit；
  4≤|T|≤12 且 |C|≤60 的 16,599 个 T 用 v25 screen_T 得 95 个 strict 命中（92 唯一），
  但 95/95 materialise 报 cyclic option dependency；acyclic option 搜索 92/92 noacyclic；
  local shortcut MILP 92/92 infeasible。无新候选。
- 证据 [v51-large-cone-surgery](reports/v51-large-cone-surgery/report.md)；未改 latest/main，未推送。

## 2026-12-25 · v50 value-set crossover probe（101 题，93 infeasible、8 time_limit）

- 在 v49 131,155 上，对 22 份近期候选输出中 164 题的多份 unique value set 取并集最小的
  两两组合，筛 |U|≤150 的 101 题，做 v24 union exact（strict_bound=|S|−1，30 s/题）。
  93/101 infeasible、8/101 time_limit；0 个严格更短程序，总 wall 约 1,088 s。未改候选/latest/main。
- 这是对新方向 path-relinking 的否定 probe，不是新机制的门槛。报告
  [v50-crossover-probe](reports/v50-crossover-probe/report.md)。

## 2026-12-25 · v49 同一刷新 variants 池（seed 20261259）：131,157 → 131,155

- 仅 **2 题各 1 步 −2**（0649、0275），输出 SHA `9cdd97c6…cd53`，Python/BigInt 1,000/1,000。
  研究候选 **131,155**，距 131,000 还有 155 步（严格低于需再省 156 步）。
- 边际已基本耗尽：v48 同池省 7，v49 只省 2；建议暂停继续加 seed。
- 未改 latest/main，未推送。报告 [v49-v21-variants](reports/v49-v21-variants/report.md)。

## 2026-12-25 · v48 v21 10 s + 刷新 variants（seed 20261258）：131,164 → 131,157

- 用 1335 个 CSV 重建 value-set variants 池（6,979 条 / 990 题，SHA `c18d3de3…1ff7`），
  跑一个 10 s v21 pass：**6 题 −7 步**（0797 71→69），输出 SHA `07ccc6fd…7e68`。
  研究候选 **131,157**，距 131,000 还有 157（严格低于需 158）。
- 未改 latest/main，未推送。报告 [v48-v21-variants](reports/v48-v21-variants/report.md)。

## 2026-12-25 · v47 v21 10 s pass（seed 20261257）：131,169 → 131,164

- **5 题各 1 步 −5**，输出 SHA `f213500d…7cd9`，Python/BigInt 1,000/1,000。
  研究候选 **131,164**，距 131,000 还有 164（严格低于需 165）。
- 未改 latest/main，未推送。报告 [v47-v21-pass](reports/v47-v21-pass/report.md)。

## 2026-12-25 · v46 v21 10 s pass（seed 20261256）：131,174 → 131,169

- **5 题各 1 步 −5**，输出 SHA `708f7e8b…f18e`，Python/BigInt 1,000/1,000。
  研究候选 **131,169**，距 131,000 还有 169（严格低于需 170）。
- 未改 latest/main，未推送。报告 [v46-v21-pass](reports/v46-v21-pass/report.md)。

## 2026-12-25 · v45 v21 10 s pass（seed 20261255）：131,181 → 131,174

- **7 题各 1 步 −7**，输出 SHA `8afccec4…3586`，Python/BigInt 1,000/1,000。
  研究候选 **131,174**，距 131,000 还有 174（严格低于需 175）。
- 未改 latest/main，未推送。报告 [v45-v21-pass](reports/v45-v21-pass/report.md)。

## 2026-12-25 · v44 v21 10 s pass（seed 20261254）：131,193 → 131,181

- **10 题 −12 步**（0909、0215 各 2），输出 SHA `f998776d…48b9`，Python/BigInt 1,000/1,000。
  研究候选 **131,181**，距 131,000 还有 181（严格低于需 182）。
- 未改 latest/main，未推送。报告 [v44-v21-pass](reports/v44-v21-pass/report.md)。

## 2026-12-25 · v43 v21 10 s pass（seed 20261253）：131,200 → 131,193

- **7 题各 1 步 −7**，输出 SHA `726c1316…e737b`，Python/BigInt 1,000/1,000。
  研究候选 **131,193**，距 131,000 还有 193（严格低于需 194）。
- 未改 latest/main，未推送。报告 [v43-v21-pass](reports/v43-v21-pass/report.md)。

## 2026-12-25 · v42 v21 10 s pass（seed 20261252）：131,212 → 131,200

- **10 题 −12 步**（0434 101→99、0337 116→114），输出 SHA `409cd4f8…dd19`，
  Python/BigInt 1,000/1,000。研究候选 **131,200**，距 131,000 还有 200（严格低于需 201）。
- 未改 latest/main，未推送。报告 [v42-v21-pass](reports/v42-v21-pass/report.md)。

## 2026-12-25 · v41 v21 10 s pass（seed 20261251）：131,224 → 131,212

- **11 题 −12 步**（0972 117→115），输出 SHA `cea915a5…f093`，Python/BigInt 1,000/1,000。
  研究候选 **131,212**，距 <131,000 还差 212。
- 未改 latest/main，未推送。报告 [v41-v21-pass](reports/v41-v21-pass/report.md)。

## 2026-12-25 · v40 v21 10 s pass（seed 20261250）：131,236 → 131,224

- **12 题各 1 步 −12**，输出 SHA `c7732f19…2921`，Python/BigInt 1,000/1,000。
  研究候选 **131,224**，距 <131,000 还差 224。
- 未改 latest/main，未推送。报告 [v40-v21-pass](reports/v40-v21-pass/report.md)。

## 2026-12-25 · v39 v21 10 s pass（seed 20261249）：131,249 → 131,236

- **11 题 −13 步**（0367 113→110），输出 SHA `b35d7329…450f`，Python/BigInt 1,000/1,000。
  研究候选 **131,236**，距 <131,000 还差 236。
- 未改 latest/main，未推送。报告 [v39-v21-pass](reports/v39-v21-pass/report.md)。

## 2026-12-25 · v38 v21 10 s pass（seed 20261248）：131,256 → 131,249

- **7 题各 1 步 −7**，输出 SHA `8126c46a…c89f`，Python/BigInt 1,000/1,000。
  研究候选 **131,249**，距 <131,000 还差 249。
- 未改 latest/main，未推送。报告 [v38-v21-pass](reports/v38-v21-pass/report.md)。

## 2026-12-25 · v37 v21 10 s pass（seed 20261247）：131,265 → 131,256

- **8 题 −9 步**（0800 74→72），输出 SHA `a10b7665…bf2f`，Python/BigInt 1,000/1,000。
  研究候选 **131,256**，距 <131,000 还差 256。
- 未改 latest/main，未推送。报告 [v37-v21-pass](reports/v37-v21-pass/report.md)。

## 2026-12-25 · v36 v21 10 s + variants（seed 20261246）：131,274 → 131,265

- 把 6,934 条历史 value sets 作为 v21 crossover variants，**9 题各 1 步 −9**；
  输出 SHA `5fdefd8d…e03b`，Python/BigInt 1,000/1,000。研究候选 **131,265**。
- 未改 latest/main，未推送。报告 [v36-v21-variants](reports/v36-v21-variants/report.md)。

## 2026-12-25 · v35 再一轮 v21 10 s pass（seed 20261245）：131,282 → 131,274

- 同配置固定新 seed：**8 题各 1 步 −8**；输出 SHA `b5ea0feb…c906`，
  Python/BigInt 1,000/1,000。研究候选 **131,274**，距 <131,000 还差 274。
- 未改 latest/main，未推送。报告 [v35-v21-pass](reports/v35-v21-pass/report.md)。

## 2026-12-25 · v34 再一轮 v21 10 s pass（seed 20261244）：131,303 → 131,282

- 同配置固定新 seed：**17 题 −21 步**；输出 SHA `507b1928…c3b0`，
  Python/BigInt 1,000/1,000。研究候选 **131,282**，距 <131,000 还差 282。
- 未改 latest/main，未推送。报告 [v34-v21-pass](reports/v34-v21-pass/report.md)。

## 2026-12-25 · v33 再一轮 v21 10 s pass（seed 20261243）：131,324 → 131,303

- 同配置固定新 seed：**17 题 −21 步**，最大 scored_0350 55→52；输出 SHA
  `1f5f7d28…cc53`，Python/BigInt 1,000/1,000。研究候选 **131,303**，距 <131,000 还差 303。
- 未改 latest/main，未推送。报告 [v33-v21-pass](reports/v33-v21-pass/report.md)。

## 2026-12-25 · v32 再一轮 v21 10 s pass（seed 20261242）：131,344 → 131,324

- 同配置固定新 seed：**17 题 −20 步**，最大 scored_0407 155→152；输出 SHA
  `6aac8bc4…94fa0`，Python/BigInt 1,000/1,000。研究候选 **131,324**，距 <131,000 还差 324。
- 未改 latest/main，未推送。报告 [v32-v21-pass](reports/v32-v21-pass/report.md)。

## 2026-12-25 · v31 再一轮 v21 10 s pass（seed 20261241）：131,362 → 131,344

- 同配置固定新 seed：40 分片 10 并发，wall 1,211 s，**16 题 −18 步**，最大
  `scored_0077 104→101`；输出 Python/BigInt 1,000/1,000，SHA `35deec02…b3a4`。
- 研究候选 **131,344**，距 <131,000 还差 344；未改 latest/main，未推送。
- 报告 [v31-v21-pass](reports/v31-v21-pass/report.md)。

## 2026-12-25 · v30 union-topK：更宽多父 union-exact，dev no win（topK 12/12 超时）

- 冻结剩余 304 题中 gap 前 12/后 12 为 dev/check；U 按 Jaccard 加 archive 值集直到 ≤300
  （K=3–6，|U| 231–295），v24 MILP 同配方，strict_bound=|S|−1，30 s wall/题/arm。
- dev 12 题 baseline 1,905：k1 对照 11 题 proved infeasible（1 超时）；topk 12 题全部
  time_limit/no feasible solution、无严格改善；gate false，check 未运行。
  这是求解瓶颈不是反证；不再直接扩大该 MILP 时间。未改 main/latest、未推送。
- 报告 [v30-union-topk](reports/v30-union-topk/report.md)。

## 2026-12-24 · v29 two-new-value：等长 frontier 后再加新值，dev 失败

- 从 131,362 baseline 冻结新 16 dev + 16 check（余池 336，4/4/8）。同 20 CPU s/题：
  single-new 与 two-new 均为 **1,777**，16/16 双回放；gate 失败（净省 0<4、胜题 0<2）。
- 第一段 686,803 候选→190 个无环等长 frontier；第二段 7,307,746 候选→0 个严格更短。
  check 未运行，停止 new-value 局部改写方向；不再扩样、不换种子、不扫参。
- 报告 [v29-two-value](reports/v29-two-value/report.md)。

## 2026-12-24 · v28 v21 10 s pass（seed 20261240）：131,391 → 131,362

- 按计划跑一轮固定新 seed 的 v21.6：10 CPU s/题、`--cpu --threads 1 --multi-temp`、
  40 分片 10 并发，wall 1,238 s。**−29 步 / 28 题**，最多 2 步（0704 114→112）；
  输出 `experiments/v28-v21-pass/out.csv`，Python/BigInt 1,000/1,000，
  SHA-256 `b6087bf0…8221`。再扫 1,219 CSV / 877 程序文件没有更短项。
- 新研究候选 **131,362**，距 <131,000 还差 362；正式归档/latest 仍 131,590，未推送。
- 报告 [v28-v21-pass](reports/v28-v21-pass/report.md)。

## 2026-12-24 · v27 归档收割：131,393 → 131,391

- v26 dev 失败后先做零假设收割：扫 1,219 个 CSV / 877 个 `id,program` 文件，只找到
  v26 dev 的 v21 对照两步（scored_0426 138→137、scored_0335 179→178），其余归档无更短项。
- 新研究候选 `experiments/v27-harvest/merged-v27-best-131391.csv`：**131,391**，
  最长 290，SHA-256 `80e41173…cd92f`，Python/BigInt 1,000/1,000 双回放一致。
  未改 `submissions/latest.json`、main、默认版本；v26 check 继续封存。
- 报告 [v27-harvest](reports/v27-harvest/report.md)。

## 2026-12-24 · v26 blocked-hub：一个新中间值未过 dev 门槛，停止

- 接续 Zip testcut 的负结果，只检验“外部引用阻塞的多使用者共享一个新中间值”假设；
  输入 H=131,393 研究候选（`merged-v23-best-131390.csv`，SHA `2851f5b1…`）与
  V19 从零 137,031（`experiments/v19-full/v19.csv`，SHA `4bd4c2ce…`），都实际存在且已重放。
- 从未被既有结构实验取过的 384 题余池冻结 dev/check 各 24 题（8/8/8，`research/v26-blocked-hub/freeze.json`）。
  四臂同 10 CPU s/题上限：**v21 3096（−2）**、旧 joint-grafts 3098、禁新值原型 3098、
  完整原型 **3098（−0；1,194,627 候选中 size_wins=0、accepted=0）**。dev gate 三项对照全失败；
  check 未运行，不扩千题、不扫种子、不调最小割。未改 main/latest、未提交 Kaggle、未推送。
- 先统计：dev H 的 3,098 值中 1,468 个有 ≥2 直接消费者（多余引用 3,129）；847 个 H∩V19
  不同配方的 direct graft 中 65 个成环、0 个严格变短，23,381 个旧祖先 / 47,045 个外部
  直接引用仍被占住。报告 [v26-blocked-hub](reports/v26-blocked-hub/report.md)。
- 0921 已在当前 131,393 中为 163 步（v23 variants）；附包 131535 SHA 精确匹配时
  `apply_0921.py` 实核为 131,534、双回放 1000/1000，仅作归档回执不覆盖当前候选。
- 既有 9 个本地提交保留；`git ls-remote` 确认远端 `research/santa-roadmap` 仍为 `ca45d5a`。

## 2026-12-23 · v22 归档全扫找回 24 题 −29 步：研究候选 131,503

- 对仓库 782 个 CSV（499 个 id+program 文件）逐题比较，发现旧 v17-f 中间文件 `best-plus-r27-v21-10s-fused.csv`(17 题)、`h-fused-r11-reconn604753.csv`(6 题)、`h-fused-r09-reconn604753-dev.csv`(1 题) 有 24 个自产合法程序短于 131,532，合计 −29 步。
- 逐题取短后 **131,503**：`src/verify.py` + BigInt 1,000/1,000，最长 290，SHA-256 `4f26d154…7a0a`；逐题来源 `docs/reports/v22-roadmap/archive-sweep-sources.csv`。研究候选，不改 `submissions/latest.json`。
- 教训：旧融合链会漏中间文件；新候选应自动与全部归档 CSV 再做一次逐题取短（只读扫描，几乎零成本）。

## 2026-12-23 · v22 roadmap 三线同预算 A/B 均未过门槛；融合研究候选 131,532

- 基线用本地 **131,535** 研究候选 `experiments/merged-best-131535.csv`（SHA-256 `a220e2fd…e4e2`），没有与 131,590 混算；官方题面 `data/puzzles.csv`。冻结 dev 24 + holdout 100（`research/v22-roadmap/cohorts.json`，排除旧实验 ID）。未改 main、默认版本、`submissions/latest.json`，未提交 Kaggle。
- ① 从零（V19 对照）：在 dev raw 阶段 5,406 个 solve 调用里找到 222 个「旧 price 胜者的节点数更大、存在 price 不高于它的更小候选」的真实案例；实现按编译步数的两阶段选择影子原型。**裸分 dev 3,487→3,496（−9）、holdout 12,475→12,485（−10，合计 −19）**；接同一 v21 3 CPU s 后 dev +15、holdout +7（合计 **+22**，仅方向性信号，非预注册）。全部双回放通过。见 [① 报告](reports/v22-fromzero/report.md)。
- ② 优化器：跨相邻目标的小窗口联合重写（值图连续切片、入口/出口边界、现有 refine/walk/split/cascade 有界重建、嵌回整题重调度并只收严格更短）。dev 与 holdout 的 A（v21 3s）对 B（窗口 3s）都是 0 改善（190 / 865 窗口，0 次接受）；设计前全窗口预扫描 7,584 次调用也 0。见 [② 报告](reports/v22-window/report.md)。
- ③ 预算调度（同一 v21.6、同总 CPU，历史 10s 日志定规则 + 1s 探针）：dev H=A=B=3327；holdout H=11958、A=11957、B=11958（`Σ(A−B)=−1`，仅 uniform 在 `scored_0483` 省 1）；实测 CPU 比 1.0003。见 [③ 报告](reports/v22-scheduling/report.md)。
- 融合：全部合法候选逐题取短得 **131,532**（−3，3 题：`scored_0275`←①B→v21、`scored_0483`←③uniform、`scored_0730`←①A→v21），千题 `src/verify.py` 与 BigInt 双回放一致、最长 290、SHA-256 `58bd83c5…f24ef`。研究候选，不改指针。总览与逐题来源：[v22 roadmap 总览](reports/v22-roadmap/report.md)。


## 2026-12-22 · shift-join 百题复核门槛未过；v21 pass6 后合并候选 131,535

- 用修复后的 CPU 预算控制在 macOS 完整重跑冻结的 shift-join 100 题：A=22,155、pure=22,162、B=22,155，Σ(A−B)=**0**（5 胜 5 负 90 平），pure 0 胜，去最大胜题后 −1；门槛失败，按协议不扩样。见 [重跑报告](reports/shift-join/sol-check-rerun/README.md)。
- v21.6 默认关闭的寄存器压力开关 `--two-stage-frac 0.45 --relax-regs 96` 在 24 题冻结 dev 上只省 2 步（只有 `scored_0334` 207→205，另有 23 平），未过门槛，check 未运行。见 [报告](reports/v21-regpressure/report.md)。
- 新 seed 20261227 的 v21 10 秒 pass（4 分片）从 131,590 到 **131,553**（−37，30 题，Python+BigInt 1000/1000），见 [pass6](reports/v21/pass6-summary.json)。把本轮两个失败门槛实验的合法单题结果与早先 8 题 shift-join 的四条已验证程序一起逐题取短，得研究候选 **131,535**（1000/1000 双回放，最长 290，SHA-256 `a220e2fd…e4e2`）；叠加 47 题、省 55 步。该候选混合多条来源，未改 `submissions/latest.json`。
- 两个后台任务由本机完成：测试到的双回放和 CPU 预算规则见上述报告；未推送、未提交 Kaggle。

## 2026-12-21 00:35 · `--version v19` 千题认证完成：137,031，输出与研究链逐字节相同

`--version v19` 从 checkpoint 137/1000 以 `--resume`、8 jobs 续跑完成 1,000/1,000：**137,031 步、最长 295**，`src/verify.py` 与 BigInt 双回放一致；输出 SHA-256 `4bd4c2ce…b0621` 与研究链 `fromscratch-...-split2-cascade.csv` **逐字节相同**，说明 `src` 的 v19 实现与 research 链完全等价。证据 [summary.json](reports/v19-from-scratch/summary.json)、[python](reports/v19-from-scratch/validation/v19.python.json)、[bigint](reports/v19-from-scratch/validation/v19.bigint.json)。

## 2026-12-20 晚 · 131,590 提升为当前最佳：V18 正式报告与 `latest.json`

按用户指示把最终候选 `merged-H-r27-v21-pass5.csv` 复制为 [`submissions/joint-best-per-puzzle-score-131590.csv`](../submissions/joint-best-per-puzzle-score-131590.csv)（SHA-256 `1c1a7f3b…ad4c5`，1,000/1,000 Python+BigInt 一致，最长 290），新增 [V18 正式报告](reports/v18.json) 并把 [submissions/latest.json](../submissions/latest.json) 从 V17 改为指向 V18；正式成绩表新增 V18 行（相对 V17 改善 415 / 持平 585 / 0 退化，省 897 步）。V17 的 132,487 CSV 作为前一代归档保留。互动报告重建、报告/统一构建 `--check` 与报告测试通过。
## 2026-12-20 · v21 第五轮 pass：当前候选 131,590

在 131,642 上以 10 秒×8 分片（seed 20261225）得 **131,590**（−52，45 题；0 非法/缺失），Python+BigInt 一致。自原 H=132,487 低 897；距 130,000 尚差 1,590。v21 各轮收益 142/113/80/44/52，趋于收敛。见 [v21 优化器](v21-optimizer.md)、[pass5-summary](reports/v21/pass5-summary.json)。

## 2026-12-20 · 带自有历史 variants 的 v21 pass4：当前候选 131,642

在 131,686 上以 `--variants-jsonl history-variants.jsonl` 跑 10 秒 pass（seed 20261224，8 分片）：**131,642**（−44，41 题；0 非法/缺失），Python+BigInt 一致。自原 H=132,487 低 845；目标 130,000 仍未达到。见 [v21 优化器](v21-optimizer.md)、[pass4-summary](reports/v21/pass4-summary.json)。

## 2026-12-20 · top-200 缺口 30 秒 v21 pass：当前候选 131,686

在 131,721 上取与公开 v21 126,756 长度差最大的 200 题，跑 30 秒/题、seed 20261223、8 分片：子集 42,151→42,116（23 题省 35），合并回全量得 **131,686**（Python+BigInt 双回放一致，最长 290）。自原 H=132,487 低 801；仍高于 130,000。见 [v21 优化器](v21-optimizer.md)、[top200-summary](reports/v21/top200-summary.json)。

## 2026-12-20 · v21 第三轮 pass：131,801 → 131,721；当前候选 131,721

在 H+R27+前两轮 v21 的最佳 131,801 上跑第三轮 10s×8 分片 pass（seed 20261222）：**131,721**（−80，73 题），Python+BigInt 双回放一致。三轮 v21 共省 335；相对原 H 低 766。仍高于 130,000 目标。见 [v21 优化器](v21-optimizer.md)、[pass3-summary](reports/v21/pass3-summary.json)。

## 2026-12-20 · 新从零线完成 V17 F 续跑：133,287；低于历史独立 F 133,345

从 137,031 新从零基线上跑 R04→R27（R23 跳过，R25 全量；R19/R23 生产版为全量）：R19 133,494、R21 133,406、R25 133,360、**R27 133,287**。该从零结果比历史 F0=137,137 低 3,850，并首次低于历史独立优化后 F=133,345（−58）。与当前最佳逐题取短为 **131,801**；随后 v21 pass3 已启动。证据 [full-chain-summary](reports/v17f/full-chain-summary.json)、[V18 从零接入](v18-from-scratch.md)。

## 2026-12-20 · 续跑 R19/R21/R25 + H 重接新种子：当前最佳 131,808

新从零 V17 F 序列续跑：R19 **133,494**（−79/64）、R21 **133,406**（−88/65）、R25 **133,360**（−46/44），R27 最后一段运行中。与 v21 10 秒两轮、H 逐题融合后的最佳路径：132,032 →（+R17）131,978 →（v21 pass2）131,865 →（+R19）131,852 →（+R21）131,829 →（+R25）131,819。另在 H+新从零融合态（132,210）上跑 reconnect-multi seed 604753（2600 trials，multibias）：**132,157**（43 题省 53，双回放一致）；把这一轮逐题并入 131,819 后到 **131,808**（11 题再省 11，最长 291，SHA-256 `16c88bc4…`）。证据：[h-reconn604753-r25-fused.json](reports/v17f/h-reconn604753-r25-fused.json)、[h-reconn604753-fused.json](reports/v17f/h-reconn604753-fused.json)。

## 2026-12-20 · 第二轮 v21 pass：131,978 → 131,865；当前混合候选 131,865

H + R14 + R17 逐题最佳 131,978，再用 v21 10 秒 pass（seed 20261221，8 分片）降至 **131,865**（−113，90 题）。两轮 v21 合计省 255；相对原 H=132,487 共低 622。Python+BigInt 双回放 1,000/1,000 一致。R19 正在继续；证据 [v21](v21-optimizer.md)、[pass2-summary](reports/v21/pass2-summary.json)。

## 2026-12-20 · v21 值集合退火首轮千题 pass：132,174 → 132,032（−142）

公开 Apache-2.0 v21.6 退火器接入 research 驱动后，首轮在 H+新从零 R14（132,174）上以 10 秒/题、8 分片跑完：**132,032**，109 题缩短、共省 142 步；Python+BigInt 双回放 1,000/1,000 一致，0 个非法候选。较原 H=132,487 低 455；纯从零 R14 为 133,807，R17 正在继续。证据 [v21 优化器](v21-optimizer.md)、[pass1-summary](reports/v21/pass1-summary.json)。

## 2026-12-20 · V19 从零阶段链接入 `src`（`--version v19`）

把 137,031 的研究从零链实现为生产 `--version v19`：新增 `staged_v19.py`（v18 raw → ladder44 → product36 → free96 → bands88 → fwalk → fsplit → rich96 → split2/cascade 的冻结配置与题域筛选），把 `cold/split/cascade/walk/latent` 五个原生工具及其头文件合入 `src/algorithms/native/`（KERNELS 19→24），新增 v19 路由与源码/题域单测。六道覆盖三层的题与 research 链输出程序**逐字节相同**（239/255/197/110/136/178）；Santa 全量测试 152 项通过（1 skip），Web 源码指纹 `web/build/santa-review.json` 已按审核刷新，统一构建与报告 `--check` 通过。千题 v19 运行（`experiments/v19-full/v19.sqlite` 检查点）进行中，完成前不宣称 137,031 已由 v19 认证。见 [V19 从零接入](v19-from-scratch.md)。

## 2026-12-20 · 新从零基线接 V17 R04/R06：134,821；与 H 逐题择短到 132,340

在 137,031 新从零基线上按 V17 F 序列跑 R04（135,296，−1,735；历史同轮 135,330）与 R06（134,821，−475；历史 134,835）。R06 结果与当前 H 逐题严格取短为 **132,340**（74 题省 147）。R09 reconnect-long 正在跑。证据 [r04-r06-summary.json](reports/v17f/r04-r06-summary.json)、[V17-F 接入](v17f-src-continuation.md)。

## 2026-12-20 · V17 F 线 11 轮续跑入口接入 `src`（`--strategy v17-f`）

之前 `src` 只有单轮 `reconnect-multi`；本次新增 `v17-f` 冻结 11 轮（R04–R27）续跑策略与 `reconnect` 原生 kernel（KERNELS 18→19），`graph_solver.py --mode optimize --strategy v17-f --baseline ...` 可在显式基线上执行整条 V17 独立 F 序列。定向测试 7 项通过、4 题真实 CLI smoke 通过（11×4 次调用、0 失败、输出不变为合法基线）；R19/R23 生产入口按全量运行。千题收益验证正在新 from-scratch 137,031 基线上进行。详见 [V17-F 接入记录](v17f-src-continuation.md)。

## 2026-12-20 · 新从零线追过 F0：137,031（−106 相对历史 F0）

在 `--version v18` 基础上逐题合入 polished 构造与值图优化：ladder44 → product36 → free96 → bands88 → fwalk → fsplit → rich96 → split2 → cascade，千题 **137,031**（1,000/1,000 Python+BigInt 一致，最长 295，SHA-256 `4bd4c2ce…b0621`）。这比历史从零父解 F0=137,137 低 106 步，但仍高于独立优化后 F=133,345；下一步按用户要求把 V17 F 线的续跑方案合入 `src`，并继续压目前最佳 CSV。证据 [from-scratch-chain](reports/v18-from-scratch/from-scratch-chain.json)、[V18 从零接入](v18-from-scratch.md)。

## 2026-12-20 · 合入 polished ladder44：从零 145,865 → 140,538

在 `--version v18` 的 raw 组合上追加 research `ladder44`（ladder 44 tries / width 9 / polish 44 / mode 31，structured 758 题），逐题验证择短：千题 **140,538**（1,000/1,000，Python+BigInt 双回放一致），713 题缩短、287 题保留 v18；bands −755、compact −4,572。研究脚本 `research/v18-p1/choose_stages.py` 与证据在 [V18 从零接入](v18-from-scratch.md)、[ladder44 汇总](reports/v18-from-scratch/ladder44-summary.json)。这是从零路线的新最好裸分，仍未改默认版本/全局最佳，`product36` 等 polished 构造继续运行。

## 2026-12-20 · V18 从零版本 `v18` 接入 src（145,865）

把 V18 P1 的 raw 构造器与共享枢纽候选合入生产 CLI：新增 `--version v18`（默认 V12 不变），将 `refine`/`bands`/`ladder` 加入原生内核（15→18）。v18 只读官方题面，raw 8 次零 polish 构造 + Bloom 共享枢纽 top1/top1+top2 候选，再逐题择短；千题 **145,865**、1,000/1,000 合法、最长 301、Python+BigInt 双回放一致。较 src 原最好从零 V14（149,374）低 **3,509 步**；其中 333 题由共享枢纽候选严格缩短（合计 888 步），667 题保留 raw。当前全局最佳 H=132,487 未变，下一步用该新从零版本接 V17 优化器并继续合入更强研究构造。详见 [V18 从零接入](v18-from-scratch.md) 与 [机器可读汇总](reports/v18-from-scratch/summary.json)。

## 2026-12-20 · V18 P1 千题扩样（+89，未改变 131,000 目标）

按用户指示把 V18 P1 的冻结配置扩到官方 1,000 题：A=146,753 → B=146,664（`Σ(A−B)=+89`，333/337/330），两臂 1,000/1,000 合法、Python+BigInt 双回放一致，无超时/失败。B 只是 top1 或 top1+top2 共享枢纽候选逐题取短；top1 单构造 149,307（相对 A −2,554），候选 2 的 2,643 步收益中 2,272 来自 `scored_0218` 的异常救援（2,579→307）；剔除该题后候选池 +95、首候选 −276。B 成本 A 的 2.72×，收益仅 0.06%。千题 R 为 146,753/146,664，H 仍为 132,487，不能据此说接近 131,000。详见 [千题扩样报告](reports/v18-p1/full-report.md)、[汇总](reports/v18-p1/full-summary.json) 与 [逐题指标](reports/v18-p1/full-metrics.csv)。随后对 r22、新 reconnect seed、cone 辅助重写和配方并集的探索均未降低 H，见 [探针记录](reports/v18-p1/post-full-probes.md)。

## 2026-12-20 · V18 P1 共享分解对照（dev/check 过门槛，未扩样）

按 [V18 计划](roadmap/v18-plan.md) 只做 P1：冻结与 V17 R03 不重叠的 24+24 固定分层题单；A 为 E1 原始构造（richraw/bands88raw/compactraw，8 次、关闭 walk/polish），B 仅从 Bloom `global_basis` 的共同依赖成本排名中取覆盖 2–3 个目标的共享枢纽，最多两个候选配置，用相同原始构造器强制计算共享枢纽并逐题择短。dev `3,953→3,942`（+11，9/11/4 胜平负），check `4,085→4,078`（+7，12/1/11），两批各 24/24 合法并通过 Python+BigInt 回放，无超时/失败，单臂实际 CPU 低于 180 秒。B 仅 top1 单构造在 check 为 −3，compact 两批净负，B 成本约 2.5–2.8× A，因此只列为扩样候选：未跑千题，未做固定后处理，未启动 P2/P3，未改默认或 `latest.json`。逐题来源、成本、回退结构、冻结哈希与复现命令见 [V18 P1 报告](reports/v18-p1/report.md)、[逐题台账](reports/v18-p1/rows.csv) 和 [指标](reports/v18-p1/metrics.csv)。

## 2026-12-20 · V17 可选生产接入与 V18 计划

`src/graph_solver.py --mode optimize --strategy reconnect-multi` 接入冻结多根重接。官方确定性 12 题 F0 样本 2,414→2,376，9 改善/3 持平/0 退化；千题 H 低预算接口冒烟 132,487→132,487，输出字节一致，均通过 Python + BigInt。默认 V12/r22、归档指针均未改。详见 [接入验收](v17-src-acceptance.md)，[V18 计划](roadmap/v18-plan.md) 尚未启动，先降低真实裸分 R，再做同预算优化器对照。


## 2026-12-20 · submissions 逐题最优归档与清理

在 `research/santa-roadmap` 对 `submissions/` 的 10 份完整提交 CSV（含 `joint-milestones`）做逐题比较：所有输入通过 `src/verify.py`，每份文件都没有任何一题严格短于 V17 H 的 132,487；逐题取最短后仍为 **132,487 步、最长 293、1,000/1,000**（391 题唯一最短、609 题等长后列优先选 H）。据此把 H 复制改名为 [`submissions/joint-best-per-puzzle-score-132487.csv`](../submissions/joint-best-per-puzzle-score-132487.csv) 作为当前唯一维护的全题最优归档，并通过 Python + BigInt 双回放。其余 10 份完整 CSV 及 milestone `rows.csv`/JSON 已移出工作区，均可从清理前提交 `12c4f21` 的 Git 历史取回。`submissions/latest.json` 改指这份新归档与 [`docs/reports/v17.json`](reports/v17.json)（v17 正式报告）；V17 属于联合构造/归档后处理路线，不改默认 V12 求解器。逐文件比较、逐题长度和复现命令见 [submissions-best-2026-12-20.md](submissions-best-2026-12-20.md)、[submissions-best-2026-12-20.json](reports/submissions-best-2026-12-20.json)。

## 2026-12-19 · V17 最终方案（F 133,345 / H 132,487）

V17 从交接的 F0 137,137 / H0 136,460 出发，经 53 轮（reconnect、multibias、slack8、逐题融合）收束为 **独立 F 133,345**、**历史融合 H 132,487**；均 1,000 题 Python+BigInt 双回放通过，H 在 400 题严格短于 F、600 题等长。累计 −3,792 / −3,973，距 130,000 还差 3,345 / 2,487（目标未达成）。逐轮尝试、最终方案和复现入口见 [V17 总结](v17-2026-12-19.md)；最终验证为 [research/v17/verify_final.py](../research/v17/verify_final.py)。中间轮次材料已从 main 树清理，保留在 Git 历史中。

## 2026-12-16 · 联合构造研究分支

从零构造择优 139,435 步，独立路线优化后 137,137 步，融合历史与进一步重接后 **136,460 步**。两份交接 CSV 均通过千题 Python 及 BigInt 回放。相对 142,224 改善 804 题、节省 5,764 步，距严格低于 130,000 还需 6,461 步。[结果、来源与复现](joint-construction.md) · [云端 Work 提示词](cloud-work.md)。

## V15 R22 答案优化

R21 提供的历史答案 **145,710 步**，R22-dev 本地输出 **145,709 步**。两份均由仓库验证器逐题回放。[独立求解、答案优化与验收范围](v15-r22.md)。

## V14 R09 可选路线

冻结后处理千题 **149,374 步**，本地历史逐题择优 **148,792 步**。默认仍为 V12。见 [验收与复现](v14-r09.md)。

## V13 R08 可选路线

冻结 R08 独立运行 149,718 步，与历史逐题择优为 149,096 步。`--version v13` 可运行集成版。见 [验收与复现](v13-r08.md)。

## 2026-12-03 · V12 成为默认求解器

V12 使用多图组合、自由基底和自适应三组候选。官方千题独立运行经回放确认 **155,443 步，1,000/1,000 合法**，较同批原有两组少 3,512 步。显式 `--version v11` 保留两组运行方式。已有 V1–V12 历史存档与集成版逐题择优的本地结果为 155,157 步。可下载的最佳归档仍为 V10 Full（164,306 步）。见 [V12 全量验收](v12-preview-acceptance.md)和 [算法演进](algorithm-evolution.md)。

## 2026-11-29 · V11 等价重构与教学系统同步

从 main `01567f3` 建立 `refactor/santa-current-solver`，把 V11 冻结研究的运行代码合并为按职责组织的单一生产求解器：

- 删除 `v9.py`/`v10.py`/`v11.py`/`rewrite.py`、`v11_frozen_fulltest/` 与七个旧内核，只保留八个冻结 C++17 内核和 `solver`/`portfolio`/`basis`/`construct`/`graph`/`schedule`/`schedule_local`/`optimize`/`common` 模块；唯一 CLI 为 `src/graph_solver.py`。
- 检查点升级为 schema 5，绑定两组组任务、输入、全部生产源码、八个内核、构建脚本、实际二进制和工具链；`--stop-after` 语义为新组任务数。旧数据库不能续跑。
- 同步教学 Markdown、互动 HTML、模拟器、架构图与成绩图、README、`AGENTS.md`、Web 构建与 CI；V11 新增完整教学章节，历史 V9/V10 章节保留原名、分数与复现提交。
- 新增 `docs/reports/v11.json`（`artifact_status: "report-only"`）并与 `docs/v11/validation.json`、`audit.json` 逐字段核对；`submissions/latest.json` 仍指向真实存在的 V10 CSV，构建器拒绝把 report-only 记录当作可下载最佳。
- 验证：四题冒烟原版/重构版均为 739 步且 CSV 字节相同；固定 Dev100 两版均为 15,948 步且输出字节相同（研究记录为 Linux/GCC 15,936，本机同工具链对照确认差异来自环境）。holdout100 与千题复跑结果见[重构验收](refactor-acceptance.md)。本次千题从官方题、全新 schema 5 检查点独立求解：**159,057 步**、1,000/1,000 合法、最长 354、4 进程墙钟约 1,378.6 秒；相对 V10 归档为 838 改善 / 81 持平 / 81 退化。与原研究 158,955 的 102 步差异来自工具链/墙钟环境，基线 worktree 的同环境千题输出与重构版**逐字节相同**（159,057、最长 354、逐题差异 0），确认差异来自环境而非重构回归。

## 2026-11-28 · V11 冻结 R16 研究结果

V11 改为两组独立候选：R8 多图组合组（`order`/`factor`/`bilayer`/`congruence` → 超图联合 MILP → 二步/三步合成）与自由基底组（`order` + 自由基底 → 三步/四步合成），两组候选逐题回放取最短。

- 正式 1,000 题：**158,955 步**、1,000/1,000 合法、最长 348；相对 V10 为 848 改善 / 70 持平 / 82 退化，共省 5,351 步（3.26%）。
- 单组：`r8` 161,446、`basis` 161,711；`r8` 严格胜 508 题、`basis` 严格胜 399 题、93 题等长。
- 固定 Dev100：15,936（V10 16,494、`r8` 16,161）。
- 2,000 个组任务，组内耗时合计约 10,464.6 秒；MILP 0.7 秒墙钟限时，跨机器复跑可能不同。
- 证据：[validation.json](v11/validation.json)、[audit.json](v11/audit.json)、[FULLTEST_REPORT.md](v11/FULLTEST_REPORT.md)；V8–V11 归档择优 158,585 见 [merged_validation.json](v11/merged_validation.json)。

## 2026-11-27 · V10 Full 合入与全量回放

V10 在 V9 的两内核/四路线/两阶段调度之上增加七个构造器和三层选择：

- **Stage 1 / joint**：四条 wide/mitm 路线全部参与调度，而不是只调度编译最短的一条；每条路线的 raw 与两轮 polish 都进入候选，按 `(nodes, length)` 排序后重新调度，严格更短才替换。
- **pressure**：`constructor_pressure` 用 `0.12·min(2,age/64)·min(4,depth)` 给字典值定价，按 `plan_cost = |P| + Σ p(外部操作数)` 选叶子和更新候选；6:3 与 6:4 两模式各试 raw/polish。
- **joint / cf**：`constructor_joint` 用 $t=ah+r, u=bh+s$ 共享枢轴，按联合代价提案；`constructor_cf` 用 $u/t$ 的连分数半收敛项生成有界比例。两者都先通过依赖完整性检查，再交给 8 序编译与 Stage 2 调度。
- **精确反馈修复**：最多两轮，统计重复计算值，枚举反推表达式补丁，按 `nodes + 0.08·excess + 0.004·area` 排序，最多 8 次编译/调度尝试；只有实际 replay 更短才接受。
- **Order Fast / Order CF**：按 `readiness(t) − 0.35·min(4, benefit(t))` 选择下一个目标；Order CF 额外对被选目标做 CF 枢轴提案。Full 在 Stage 3、order_fast、order_cf 三者中取严格最短。

正式 1,000 题结果：**V9 175,604 → V10 Stage 3 165,110 → V10 Full 164,306**；改善/持平/退化 **857/143/0**，最长 349；order_fast 胜 102 题、order_cf 胜 131 题、Stage 3 胜 767 题。逐题分数归档为 [v10-full1000-metrics.csv](reports/v10-full1000-metrics.csv)，正式报告为 [v10.json](reports/v10.json)。

固定留出集 100 题消融：V9 18,192；Stage 1 17,023；Stage 3 16,912；Stage 3+Order 16,902；Stage 3+Hybrid 16,844；Adaptive 16,874；Full **16,842**。Full 的 worker 秒数约 1,958.9（4 进程）；正式 1,000 题逐题秒数合计 18,524.7，中位数 10.44 秒。

本次工程验收实际执行：交付 CSV 全量回放 1,000/1,000=164,306（最长 349）；七个内核编译；V10/V9 CLI、检查点/恢复、独立验证；本机 10 道代表性题（含 order_fast/order_cf 胜出题，总分 1,565）和固定留出集 100 题（总分 16,842，与归档一致；本机重解 20 改善/80 持平/0 退化，归档消融记为 19/81）独立重解。4 道逐题分数差异在本机用冻结研究代码重跑后与本移植版逐程序一致，归因于工具链/容器迭代顺序。**未执行**：本次合入没有在 macOS/Apple Clang 上重跑完整 1,000 题，因此不声称独立复现 164,306；研究运行是 Linux/GCC 14.2.0 + Python 3.13.5。检查点升级为 schema 4（`v10-functional`），V9 仍可用 `--version v9`，但旧 schema 3 检查点需回到产生它的提交恢复。计划偏离与未完成项见 [V10 偏离记录](santa-v10-task-deviations.md)。

以下记录早期参考程序实验。

## 问题建模

每题的状态由当前寄存器值和已覆盖目标组成。每条指令读取两个寄存器，再写入一个寄存器，写入位置可以与输入相同。加减乘除每次均计一步，除法要求整除。每题最多 4,096 步，提交 CSV 的每个程序单元格最多 128 KiB。1,000 题的步数直接求和，任何一题非法会导致整份提交被拒绝。

例如初值为 3、目标为 9、27、81 时，先算 3×3 得到 9，再用 9×3 得到 27，最后用 9×9 得到 81。三个目标都未出现在初值中，每步最多引入一个新目标，因此这三步已达该题下界。

## 早期参考程序的求解方法

1. 先用当前寄存器中的值直接生成目标。搜索停滞时，枚举一步可达的中间值，优先选择能让多个未覆盖目标下一步变得可达的中间值。
2. 对剩余目标用多进制拆解。宽进制方案尝试 31、48、64、81、128、256 和 512，按需构造余数。需要时用 `bq − r` 代替 `bq + r`，前提是乘积不超过该题的上限。构造相邻目标时可复用商、余数和中间积。
3. 保留首次覆盖目标的指令及其依赖，然后根据后续使用重新分配寄存器，复用原本需要重新生成的数值。逐条回放，逐题保留最短的合法候选。

4. 对不足 25 个合法数值的小题，用 A* 搜索最少指令。对较大题，根据寄存器内已有的商和余数在多个进制间切换。最后回看生成的算术链，用已有数值替换只为某个结果服务的中间计算，回放后逐题选优。

## 1,000 道正式题结果

| 方案 | 总指令数 |
| --- | ---: |
| 官方示例提交 | 1,490,379 |
| 第一版多进制基线 | 425,694 |
| 第一版加中间值搜索、带符号余数及寄存器复用 | 391,003 |
| 第一版加宽进制方案 | 285,527 |
| 上一版逐题选优 | 285,288 |
| 混合进制、算术链重写与小题精确搜索 | 272,748 |
| 官方示例起点压缩（自产结果连续三轮 `--refine`） | 270,450 |
| 值图改写器（锚点 ± 偏移 + 双指令重推，迭代三轮） | 269,706 |
| 值图改写器多轮 + 逐题取最短合并 | 269,611 |
| 锚点变体搜索（跨度/方向/倍增）+ 两轮合并 | 269,474 |
| 追加变体 6/7 与倍增变体 5 后再合并 | 269,413 |
| 有理链改写 `t = (a·p + c)/q` + 合并 | 269,385 |
| 有理链 p,q 上限放宽到 256 后再合并 | 269,369 |
| 历史参考程序加入两步中间值，做共享值图搜索 | 266,406 |
| GitHub 269,369 版单独做同样搜索 | 264,773 |
| 两个共享值图搜索结果与 GitHub 基线逐题合并 | **263,575** |

早期从本地 285,288 步提交文件继续优化，少 12,540 步（4.40%）。有 951 道题变短。求解器和独立回放器均验证了全部 1,000 道题，最长程序 526 步。该分数为本地计数，待上传 Kaggle 核对。

随后改为从官方 `sample_submission`（1,490,379 步）出发：先生成一版，再以自产结果为起点连续压缩三轮，逐题保留更短程序，得到 **270,450**。1,000 题全量回放通过。该版提交为 `elf-calculator-score-270450.csv`（历史 CSV 已移出工作区，可从提交 `64db409` 取回），与官方示例逐题比较，1,000 题均为更短程序、无一逐字节相同。

## 共享值图大邻域搜索（2026-11-24）

搜索从自研的 270,771 步和 269,369 步提交分别出发。对每个值枚举之前出现的操作数，再从按位宽优先选取的 72 个候选值中构造额外的两步中间值，每个节点最多尝试 24 个此类替代项。每题运行 1,000 轮，随机扰动一小组活跃依赖并以全部目标共用的节点数择优。搜索后的图尝试三种求值顺序，每个程序回放后再与参考比较。两路输出分别为 266,406 和 264,773 步，逐题保留最短合法程序后为 **263,575** 步。正式 1,000 题通过仓库回放和独立回放，453 题较原 GitHub 基线更短，547 题持平，最长 525 步。

历史提交 CSV 为 `elf-calculator-score-263575.csv`（提交 `64db409`）。

## 公开前沿方案对比（2026-11-23）

对公开前沿提交（128,513，见 [对比分析](frontier-analysis.md)）做了逐格阅读与差距测量：该 notebook 只校验并复制一份公开的"逐题最短程序"数据集，不含求解算法。按目标位宽分档对比，我们的每题目标平均指令数在各档都约为其 1.8 倍；对 1,000 题的随机性与共享结构检验显示目标基本是随机大整数，差距来自联合搜索而非某种解析结构。

当时的值图改写器（见[历史实验代码](https://github.com/Leonardo-F/kaggle-lab/blob/378f74bda50672bc298a636a9a0032c92fd3bcf5/competitions/santa-2026/legacy/graph_polisher.py)）把程序产出的所有值当作操作数做单/双指令重推、锚点 ± 偏移重推（偏移递归构造），每步回放校验、只保留更短结果；多轮结果再逐题取最短合并。修正"锚点改写只按整题长度择优"后，对正式集迭代打磨、再做锚点变体搜索（跨度 4–16、单向/双向、`anchor*k ± gap` 倍增锚点）并逐题取最短合并，得到 **270,450 → 269,369**（少 1,081 步，−0.40%；281 题变短、719 题持平、0 题变长，最长程序 525 步），独立回放 1,000 题通过。归档为 `elf-calculator-score-269369.csv`（中间版本 269,706、269,611、269,474、269,413、269,385 同样在提交 `64db409` 中；本地 `submissions/` 只保留 V7 与 V8 的 CSV）。

各轮总步数为 269,911、269,804、269,741、269,739、269,739，逐题合并后为 269,611。各变体单独结果为 269,422–269,609，合并后为 269,474。追加变体、倍增锚点与有理链改写后，分别达到 269,413、269,385 和 269,369。

仍与公开前沿（128,513）差约 2.1 倍：该分数是社区逐题最优程序的并集，单算法难以匹配；剩余差距需要"全局共享中间值搜索"而非继续加局部改写规则。

当前独立算法的复现命令见[算法演进](algorithm-evolution.md)。

[官方题面与评分](https://www.kaggle.com/competitions/santa-2026/overview) · [数据与规则](https://www.kaggle.com/competitions/santa-2026/data)

## 2026-11-25 · V6 完整复跑

仓库版 V6 以原始题目为唯一输入，4 进程、180 轮节点搜索和 300 轮路径搜索，耗时 1015.1 秒。1,000 / 1,000 题合法，总计 **204,255 步**、最长 587 步；每题长度和输出 SHA-256 均与交接包一致。交接包的阶段消融与样本统计详见[算法演进](algorithm-evolution.md)，本次复跑证据见 [V6 报告](reports/v6.json)。结果为本地验证，未提交 Kaggle。

## 2026-11-25 · V7 完整复跑与检查点框架

仓库版 V7 只读官方 `puzzles.csv`，用 9 个进程和本轮新建的 SQLite 检查点全量求解 1,000 题，耗时 **878.73 秒**。阶段总分为 **204,255 → 200,987 → 200,034 → 199,675 → 199,675 → 198,388**；717 题改善、283 题持平、0 题变差，最长 564 步，独立回放 1,000 / 1,000 通过。生成的 CSV 与交接包内的 `elf-calculator-independent-v7.csv` **逐字节一致**（SHA-256 `0bd4c26ac3ba32c5fb6aced54e14e6269fde836dbfe671f51cbdb116eb7dacef`，本地归档为 `submissions/elf-calculator-independent-v7-score-198388.csv`），每题程序也逐条相同。

本轮同时把交接包的 `v6_trace.py` 合并为 V6 的可选 `trace=True` 返回接口，避免维护两份 V6 实现；`src/checkpoint.py` 与 `graph_solver.py` 的 `--checkpoint / --resume / --stop-after` 支持断点续跑，检查点绑定输入 SHA-256、源码 SHA-256、Python 版本和全部搜索参数，`--jobs` 可以变化。`PRAGMA integrity_check` 返回 `ok`，1,000 条记录全部重放通过。实验日志和 SQLite 只保留在本地；V7 的答案 CSV 已入库为 `submissions/elf-calculator-independent-v7-score-198388.csv`。

来源包为 `santa_v7_work_handoff_repacked_198388.zip`。60 题消融、`--retain-v6-graphs` 对照和 4 进程 2,002.7 秒的恢复耗时是交接包记录，本次没有重跑这些样本；本次复跑只读官方题目，历史 CSV 仅在求解完成后用于逐题审计。

## 2026-11-25 · V8 Final 完整复跑

仓库版 V8 Final 只读官方 `puzzles.csv`，用 9 个进程和本轮新建的 SQLite 检查点全量求解 1,000 题，耗时 **1174.13 秒**。冻结管线的阶段总分为 **198,388 → 198,374 → 195,705 → 195,090 → 194,881 → 194,819 → 194,797 → 194,444**；775 题较 V7 改善、225 题持平、0 题退化，最长 535 步，独立回放 1,000 / 1,000 通过。

本次输出与提供的 `submission_v8.csv` **逐字节一致**（SHA-256 `6f15091bcfddf4335f69126c2088696dfa7a9a3fcb9c4de6dbaa448aca1279fd`），每题程序也逐条相同；该 CSV 仅在求解完成后用于审计，未作为任何求解输入。研究包的 8 题冻结样本（`06_v8_final_lab_dev8`，1,619 步）也逐题复现。`PRAGMA integrity_check` 返回 `ok`，1,000 条记录全部重放通过。

V8 的正式管线由 `v8_rewrite`（双运算改写与图编译）、`v8_three`（三运算改写）、`v8_group`（严格／等成本成组重构）、`v8_register`（寄存器优化）和入口 `v8.py` 组成。开发期的模拟退火、共享中性重写和额外组合候选没有合入 main。来源包为 `santa_v8_research_final.zip`；包中的 100 / 60 / 28 题抽样只用于机制验证，全量成绩以本次逐题指标累加为准。

## 2026-11-25 · V8 等价重构与全量复现

在 `refactor/santa-v8` 分支上，把 `src/algorithms/` 从 14 个按版本组织的文件重构为 7 个按职责组织的模块：`common`（运算、回放、固定进制、共享 DAG 编译）、`construct`（自适应构造、反查、邻近商、乘积/模余数）、`graph`（提取、闭包、融合、路径选择）、`rewrite`（双/三运算、等成本、成组修复）、`schedule`（三种编译/调度）和 `solver`（唯一公开 `solve`）。V1/V2 等不在 V8 调用链上的重复实现删除；历史 V1–V8 由提交 `9337a354` 的独立 worktree 复现。V4/V5 两个近乎相同的构造器合并为同一参数化实现，关闭乘积与模余数开关时与 V4 完全一致；共享的值 DAG 编译器从 4 份内联副本抽为 1 个函数。文件数减少 50%，物理行数因可读排版由 2,126 增至 2,525，但运行依赖从多级版本转发压缩为功能模块 DAG。

重构后的默认入口只运行当前求解器，`--version v8` 为兼容别名；旧版本参数会明确报错并给出固定提交的 worktree 命令。检查点绑定输入、CLI、检查点、验证器与 `algorithms/` 全部源码、Python 版本和全部搜索参数，旧布局 SQLite 会被明确拒绝。

2026-11-25 用 6 个进程和新建的 SQLite 检查点从官方 `puzzles.csv` 独立全量求解 1,000 题，耗时 **2,421.59 秒**（同时另有一个 4 进程的冻结基线复跑，非等资源 benchmark）。结果 **194,444 步**、1,000/1,000 合法、最长 535 步；八阶段总分为 **198,388 → 198,374 → 195,705 → 195,090 → 194,881 → 194,819 → 194,797 → 194,444**，775 题较 V7 改善、225 题持平、0 题退化。输出 CSV 与归档 V8 **逐字节一致**（SHA-256 `6f15091bcfddf4335f69126c2088696dfa7a9a3fcb9c4de6dbaa448aca1279fd`），1000 条检查点记录全部重放通过，`PRAGMA integrity_check` 为 `ok`。冻结基线另一次全量复跑用于逐题八阶段指标对照；逐题程序、指标、测试、文件统计和命令见 [重构报告](reports/v8-refactor.json)。另用 practice 数据独立核验 200/200 题合法，40,207 步，最长 557 步，耗时 373.0 秒（8 进程）。重构只做等价迁移，没有混入 V9 算法改动。

## 2026-11-26 · V9 合入与全量独立复跑

在分支 `feat/santa-v9` 上把冻结 V9 移植进功能化模块并完成发布验收。基线 HEAD 为 `2875199`（V8 功能化布局与全量验收记录），历史 V1–V7 仍固定在提交 `9337a3549bea09257cbf36ae1f8da2cbd452942b`。

算法上，V9 用两个冻结的 C++17 原生构造内核（`algorithms/native/constructor_wide.cpp`、`constructor_mitm.cpp`，RNG 1909、每个目标反向递归深度 5、每值最多 3 条表达式）替换 V8 的 Python 构造与重写链：Stage 1 严格按 `wide 6:3 → wide 6:4 → mitm 6:3 → mitm 6:4` 四条路线构造，每条路线先用 8 个确定性顺序编译（seed 919），再经两轮 polish（每轮只评估 top 20 值）重新编译，严格更短才替换、等长保留先到路线；Stage 2 从 Stage 1 程序提取首现 DAG，用种子 202609、32 次根置换、压力三元组 `(overflow, peak, area)` 排序取前 12 个顺序，每组再试 6 种淘汰/求值策略，所有候选实际回放，只有严格更短才替换 incumbent，达到 DAG 节点下界即提前停止。冻结管线没有 LNS、全局锚点或大整数构造；`nodes` 只是固定 DAG 的下界。

工程上，`SOLVER_VERSION = "v9"` 是唯一版本权威（CLI `DEFAULT_VERSION` 引用）；`native/build.py` 在求解前构建内核到 git-ignored 的 `experiments/native-build/`，把编译器/版本/flags/源码哈希/二进制 SHA-256 写入 manifest；检查点升级为 schema 3，绑定输入 SHA、全部生产 Python、两个 `.cpp`、兼容头、`build.py`、实际二进制哈希、编译器/平台/参数，旧 V8/schema 2 检查点拒绝恢复并提示 V8 基线提交 `2875199`；`web/build/build.py` 用 AST 静态读取唯一版本字面量并把 cpp/header/build.py 纳入源码清单（普通构建不编译求解器）；模拟器回放槽位更新为 V1–V9（当前 V9，混合 CSV 用自定义标签回放）。新增独立后处理工具 `src/merge_submissions.py`，不属于求解管线。

**本次独立全量复跑（正式 1,000 题，从零）：** 分数 **175,604**、1,000/1,000 合法、最长程序 **415**；Stage 1 总分 **182,205**、Stage 2 节省 **6,601**（3.6228%）；对 Stage 1 **394 改善 / 606 持平 / 0 退化**；对 V8 **833 改善 / 30 持平 / 137 退化**，较 V8 节省 **18,840**（9.689%）。本机 Apple Clang 21.0.0（C++17、`-O3`，通过 `native/compat/bits/stdc++.h` 兼容头）+ Python 3.13.2，6 个进程，`session_elapsed_seconds` 约 **443.85 秒**，使用新 SQLite schema 3 检查点、无 resume。本机输出 CSV SHA-256 `05e7b630f9b9a26889a74e09dbc1317ece799e5d28d948ce28c02b99b0660cb8`。完整记录见 [v9.json](reports/v9.json)；逐题位宽桶与阶段对照见[算法演进](algorithm-evolution.md)。

**与冻结研究记录的对照：** 原始研究包 archive SHA-256 为 `b1d338d2…`，其全量报告 `v9_stage2_full_report.json` 记录 1,000 题、175,604、Stage1 182,205（resume 8 行、剩余 992 行 797.97 秒，Python 3.13.5/GCC 14.2 构建信息），原始研究配置/日志/耗时不能与本次本机复跑直接比较；逐题对照 CSV 与运行日志哈希见 [v9-stage2-ablation.json](reports/v9-stage2-ablation.json)。本机输出与冻结研究包 CSV（SHA-256 `5ab0b72c170272591f4d9485730b9805c82d9b2b857827bc017ab53ca3f3ce63`）**不是逐字节相同**：逐题程序 999/1000 相同，唯一差异题 `scored_0775` 两版程序等长（均 181 步）但寄存器选择不同；两阶段总分、逐题分数/节点/调度尝试数与逐题选择性差异桶完全一致。用冻结研究源码在本机重新编译运行会得到与移植版完全相同的程序，因此该差异归因于本机 Apple Clang 工具链与冻结记录 Linux GCC 工具链在等分候选平局时的顺序差异，不是移植逻辑差异。**不声称逐字节复现或"精确复现 5ab0b72"**。

**练习集与混合归档：** 练习 200 题独立复跑为 **36,045 步**、200/200 合法、最长 413、Stage 1 为 37,742、Stage 2 节省 1,697（86 改善/114 持平/0 退化），约 131.15 秒；V8 重构报告记录的练习成绩为 40,207 步。练习集是独立数据集，不能与正式题混算。V8+V9 混合归档为 **174,884 步**、最长 392：V8 严格更短 137 题、V9 胜出 863 题（其中 30 题平局按"平局取 V9"），较独立 V9 再省 720 步；由 `src/merge_submissions.py`（独立后处理工具，先完整验证两份输入再逐题取短）生成，不是算法版本、不进入正式独立版本曲线。混合 CSV SHA-256 `fe973ac4ed3ec8a587e18ce31b922daae4ec1060ad2bdc511d2130960978942a`，归档路径 `submissions/elf-calculator-merged-v8-v9-score-174884.csv`，报告 [v8-v9-merged.json](reports/v8-v9-merged.json)；与用户上传的参考混合文件 999/1000 程序相同（同 `scored_0775` 等长差异），分数与最长步数一致。

**测试、构建与验证状态（全部实际执行）：**
- Santa Python：`python3 -m unittest discover -s tests -p 'test_*.py'` → **98 tests OK**；Santa Node：`node --test tests/test_replay.cjs` → **7/7 pass**。
- 统一 Web：`python3 -m unittest discover -s web/tests -p 'test_*.py'` → **17 tests OK**；`python web/build/build.py --check` → exit 0。
- 报告构建：`python3 docs/build_report.py` → 重建 `Santa-2026-Interactive-Report.html`；`python3 docs/build_report.py --check` → exit 0（up to date）。
- 原生构建：`python3 src/algorithms/native/build.py` → 两个内核构建成功并写入 manifest；重复 `ensure_built(force=True)` 二进制 SHA 稳定。
- 其他赛题（共享 Web 构建后回归）：装箱 Python **27 tests OK**、装箱 Node **15/15 pass**、量子 Python **13 tests OK（无 skip）**（本机用 `/tmp` 临时依赖目录安装 requirements，未改动仓库）。
- 浏览器真实验收（Google Chrome 158.0.8127.88 headless，macOS 27.0.1 arm64）：模拟器页 **23/23** 项通过（V1–V9 槽位、三步教学解、BigInt、V7/V8/V9/混合 CSV 回放、自定义槽位、非法 CSV 反馈）；互动报告/统一入口/互动页 **26/26** 项通过（V9 成绩与独立曲线、混合单列、MathML、V9 章锚点、V8 重构面板、内嵌模拟器回放、390px 窄屏、`#santa`/`#squares`）。三份单文件在 `file://` 下打开且拦截全部 http(s) 请求；互动页用本地 HTTP 检查相对路径。未在 Safari/Firefox 或真实手机设备上验证。
- 归档 CSV 独立复核：V9 `175,604`、V8 `194,444`、V8+V9 混合 `174,884`，三者均 1,000/1,000 合法；`git diff --check` 通过。
- 提交链：`c404706`（V8 报告校验收尾）、`d3f4cae`（V9 功能化合入，即 [v9.json](reports/v9.json) 的 `solver_commit`），后续提交记录复现证据与文档/Web 重建。分步提交中的中间态不单独视为可发布构建，最终分支以完整测试与 `--check` 为准。

**限制与未完成项：** 175,604 是本地独立验证的指令总数，不是 Kaggle 榜单成绩，未做 Kaggle 提交；全局最优未知，`nodes` 只是固定 DAG 下界；本机工具链有 1/1000 等长程序平局差异（分数不变）；冻结 V9 未使用 LNS/锚点/大整数构造；V10 已在此后合入，见本条之后的 2026-11-27 记录；仓库内互动报告 HTML 与统一入口由根代理重建并做浏览器验收，本文档不声称已重建或已人工逐项验证。

**V8 重构任务书收尾：** 原 `docs/santa-v8-refactor-plan.md` 的收尾要点已并入本记录与[算法演进](algorithm-evolution.md)：V8 等价重构已完成并通过 1,000 题逐题/八阶段一致验收（报告 [v8-refactor.json](reports/v8-refactor.json)，固定对照 [v8.json](reports/v8.json)，代码重构提交 `0ec0ec0`，基线提交 `9337a354`、V8 功能化布局基线 `2875199`）；V9 直接从功能模块演进而非新增版本文件；全部算法从官方题目独立求解、历史答案仅用于回放与回归比较；未获明确同意不推送。该任务书在记录完成后从工作树移除，历史原文可从固定提交查看：[santa-v8-refactor-plan.md](https://github.com/Leonardo-F/kaggle-lab/blob/287519977aa85a19ef9e3074e6bfd2b9e578b5c3/competitions/santa-2026/docs/santa-v8-refactor-plan.md)。


## 2026-11-26 · V9 最终验收（Linux + GCC 参考工具链）

在 V9 合入远程 `main`（`8858a6a`）之后，从最新 main 建立本地分支 `fix/santa-v9-final-acceptance` 完成最终验收；本轮不修改冻结 V9 的搜索策略。

**原生编译器缓存修复（P0-1）：** 发现并修复 `native/build.py` 的两处真实问题——`_manifest_matches()` 不比较显式 `SANTA_CXX`（缓存 Clang 构建可能静默满足 GCC 请求），以及 `_build_locked()` 在因其他原因重建时优先复用旧 manifest 编译器。修复后显式编译器经 PATH/绝对路径/symlink 解析后拥有最高优先级；manifest schema 2 比较 resolved 路径/版本/family/flags/compat/源码与二进制哈希；显式编译器缺失或不可用会明确报错且不回退；`construct.py` 的二进制缓存按 manifest 签名失效；AppleDouble `._*` 元数据排除出源码指纹。新增 `tests/test_native_build.py` 15 个回归测试，覆盖缓存复用、Clang↔GCC 切换、显式编译器不存在/不可用、源码变化、二进制篡改、`--force`、manifest 字段冲突、检查点因编译器变化拒绝恢复等场景（本机 macOS 与 Linux GCC 双环境实际通过）。

**Linux + GCC 参考工具链全量复现（P0-2）：** Ubuntu 25.04 / Linux 6.14 aarch64（6 vCPU）/ `g++-14 (Ubuntu 14.2.0-19ubuntu2) 14.2.0` / glibc 2.41 / `libstdc++-14-dev` / Python 3.13.3；`SANTA_CXX=/usr/bin/g++-14`、`-O3 -std=c++17`、GCC 二进制 `constructor_wide 9682b6e6…`、`constructor_mitm 8379e5b3…`。全新 schema 3 检查点、6 进程、从官方 1,000 题独立求解：**175,604 步、最长 415、1,000/1,000 合法、Stage 1 182,205、Stage 2 节省 6,601（394/606/0）、耗时 443.96 秒**；检查点 1,000 条、`PRAGMA integrity_check=ok`。输出 CSV SHA-256 为 `5ab0b72c170272591f4d9485730b9805c82d9b2b857827bc017ab53ca3f3ce63`，与冻结 V9 记录**逐字节一致**；7 个位宽桶与逐题指标 0 差异。历史归档 CSV 不被替换：仓库中的 V9 CSV 仍是 macOS 独立运行的 `05e7b630…`，两者都是合法独立的 175,604 结果。

**同工具链全量等价性（P0-3）：** 在完全相同的 VM/Python/GCC/源码/flags/参数/种子下，用冻结研究实现（本地重建 GCC 二进制，耗时 429.97 秒）与当前功能化移植实现分别独立求解 1,000 题。逐题对照：最终程序 **0/1,000 差异**、Stage 1/Stage 2/DAG 节点/调度尝试/四条路线（含失败状态）全部 0 差异，两者与冻结记录互相一致，三份 CSV（冻结、参考实现、移植实现）逐字节相同；`scored_0775` 在 GCC 下三者也完全相同（181 步）。因此同工具链全量等价性验收通过，macOS 差异确认为工具链平局行为。

**归档回放与混合重建（P1-1）：** 用官方题与 `src/verify.py` 完整回放 V8 1,000/1,000=194,444（535）、V9 1,000/1,000=175,604（415）、混合 1,000/1,000=174,884（392），哈希与报告一致；用 `src/merge_submissions.py` 重建混合到临时目录，137/863/30 平局、公式错误 0、与归档文件逐字节一致。

**验收证据与 CI（P1-2/P0-4/P1-3）：** 新增 [v9-integration.json](reports/v9-integration.json) 工程验收报告（不进入 V1–V9 成绩曲线）与 `tests/test_acceptance_report.py` 一致性测试；已合入 main（`8858a6a`）的 GitHub Actions [run 45673883392](https://github.com/Leonardo-F/kaggle-lab/actions/runs/45673883392) 实际结果为 **success**，含 C++17 原生构建步骤，全部 16 个步骤通过。历史指纹抽查：`v8.json` 4/4、`v8-refactor.json` 10/10 与记录提交一致。

**文档与生成物（P1-4/P2）：** 更新本文件、赛题 README、报告目录说明、AGENTS 规则；重建互动报告与统一 Web 入口并 `--check`；按流程刷新 `web/build/santa-review.json`；`version-scores.png` 已由更新后的 `version-scores.mmd` 重新渲染为 V1–V9（不再保留"PNG 只覆盖 V1–V5"的过期说明）；`.gitignore` 增加 `._*`。

**最终测试计数（实际执行）：** 本机 macOS：Santa Python **120 tests OK**（含 7 个验收报告一致性测试、15 个原生构建缓存测试）、Santa Node 7/7、Web Python 17、装箱 Python 27 + Node 15、量子 Python 13；报告与统一入口 `--check` 均 exit 0；`git diff --check` 通过。Linux GCC 14.2.0 环境：Santa Python 同一套 **120 tests OK**（test_verify 5、test_merge 11、test_checkpoint 11、test_solver 27、test_native_build 15、test_report 44、test_acceptance_report 7）；原生构建在两种编译器下均成功。浏览器：上一轮验收中离线自动化矩阵为模拟器 23/23、报告/统一入口/互动页 26/26；本轮重建后用 Chrome 158 headless 冒烟复核通过（报告页含 V9、175,604、参考工具链复现说明与 9 条成绩条，无页面错误；统一入口可离线加载）。本轮完整 Playwright 矩阵在重建后复核时遇到 headless 会话挂起，已终止并如实记录。

**合入与 CI：** 本轮验收已合入远程 `main`（merge `0d23ea1`），GitHub Actions [run 45710069227](https://github.com/Leonardo-F/kaggle-lab/actions/runs/45710069227) 全部步骤 success。**限制：**GCC 环境为 Ubuntu 25.04/GCC 14.2.0/Python 3.13.3（冻结记录 Python 3.13.5）；浏览器仅 Chrome 158 headless；历史指纹为抽查；V9 无全局最优性证明；未开始 V10。
