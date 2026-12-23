# v25 cone-surgery

「coupled multi-output sub-cone surgery」原型：从 `merged-v23-best-131410.csv`
（实际 131,415，SHA `0ecde728…`）出发，对同一题选 1–3 个目标 `T`，删掉它们的
**专属锥**，在剩余值集上重推 `T`，看能否得到严格更短（`|S'| < |S|`）的合法程序。

**结论（详细见 [报告](../../docs/reports/v25-cone-surgery.md)）**：
5 道最高 gap 题（scored_0729/0610/0771/0218/0269）上**没有找到严格改进**。
`src/`、`main`、默认版本、`submissions/latest.json` 未动；没有 commit/push。
完整 accept 路径（schedule → replay → `src/verify.py` → `replay.cjs`）在合成
coupled-pair self-test 上验证通过（5 → 4 步）。

## 定义

对 baseline 程序 `p`，`cone_graph.graph(q, p)` 给 first-definition 值图 `g`：

- `S`：non-start 值集合（当前候选 `len(program) == |S|`、无重复定义）；
- `anc(t)`：target `t` 的全部祖先值；`desc(v) = {t : v ∈ anc(t)}`（`v` 被哪些 target 依赖）；
- 对目标子集 `T`（1–3 个）：

```
C(T) = { v ∈ S : desc(v) ⊆ T }        # 专属锥：只被 T 使用的中间值（含被删 target 本身）
U0   = starts ∪ (S \ C(T))            # 闭合、覆盖 T 之外的 target
```

删掉 `C(T)` 后 `U0` 仍是 closed；用新值（layer-1 值 `R1 = {op(a,b) ∉ U0 : a,b ∈ U0}` 等）
重建 `T`，新值数 `cost`；`cost < |C(T)|` 即严格更短（`|S'| = |S| − |C| + cost`）。

## 入口

| 文件 | 作用 |
|---|---|
| `analyze_cones.py` | 锥结构 survey：`desc` 直方图、按 `|C(T)|` 排名的 T 候选、1-step 直接可重建数 |
| `screen_cones.py` | **全量 1-step 屏幕**：枚举所有 1–3 目标候选（5 题 25,923 个），统计 `direct_saving` |
| `screen_twostep.py` | **2-step 屏幕**：R1 中间值 + 选项集合 + 最小 union DFS（`min_union`） |
| `local_milp.py` | **local shortcut MILP**：universe `U0 ∪ C(T) ∪ P`，`P` = 参与 C(T) 节点 ≤2-step 派生的 R1 值；U0 免费，C∪P 计数 |
| `scan_local.py` | 对 survey 的 top-k 锥批量跑 local MILP |
| `scan_local_sizes.py` | 对最佳 3 个 single / 3 个 pair 锥批量跑 local MILP（补 T=1,2 覆盖） |
| `local_atoms.py` | **expanded atoms MILP**：R1 值当 atom（1 步 → 无 z 变量），P 反复扩张 92 → 1,301 → 16,066 |
| `mini_surgery.py` | **v21.6 mini puzzle**：leaves 作 `starting_values`、`T` 作 targets，跑 `v21_triwalk_pro` |
| `cone_surgery.py` | **accept 路径**：把 2-step hit 物化成 g' → `cone_graph.schedule` → replay 检查；`--self-test` 合成耦合对（5→4）+ 双回放 |
| `summarize.py` | 汇总所有 JSON → `experiments/v25-cone-surgery/{summary.json,ledger.csv}` |

## 关键结果（5 道高 gap 题）

| 层 | 测试量 | 严格改进 |
|---|---:|---:|
| 全量 1-step 屏幕 | 25,923 cones | 0（87 个 `saving=0` 等长命中） |
| 2-step 屏幕 | 543 cones（143 single + 200 pair + 200 triple） | 0 |
| local shortcut MILP（distinct） | 60 cones（30 tri + 15 single + 15 pair），全部 `optimal=|C|` | 0 |
| expanded atoms（0729 top triple） | P=92→1,301→16,066，`optimal=22` | 0 |
| v21 mini puzzle | 10 cases（5 triple + 5 single） | 0 |
| self-test（合成 coupled pair） | 1 case | **5 → 4**（双回放通过） |

## 复现（在 `competitions/santa-2026/` 下）

```bash
# 1) 锥结构 + 全量 1-step 屏幕
python research/v25-cone-surgery/analyze_cones.py \
  --ids scored_0729,scored_0610,scored_0771,scored_0218,scored_0269 \
  --out experiments/v25-cone-surgery/cone-survey.json
python research/v25-cone-surgery/screen_cones.py \
  --ids scored_0729,scored_0610,scored_0771,scored_0218,scored_0269 \
  --top-n 6000 --out experiments/v25-cone-surgery/screen-5-all.json

# 2) 2-step 屏幕（singles 全量；pairs/triples top-40 by |C|）
python research/v25-cone-surgery/screen_twostep.py --stage singles \
  --out experiments/v25-cone-surgery/twostep-singles-5-v2.json
python research/v25-cone-surgery/screen_twostep.py --stage pairs --top-per-size 40 \
  --out experiments/v25-cone-surgery/twostep-pairs-5.json
python research/v25-cone-surgery/screen_twostep.py --stage triples --top-per-size 40 \
  --out experiments/v25-cone-surgery/twostep-triples-5.json

# 3) local shortcut MILP（top-6 锥 + 最佳 3 single/pair）
python research/v25-cone-surgery/scan_local.py --top 6 --time-limit 30 \
  --out experiments/v25-cone-surgery/local-scan-5.json
python research/v25-cone-surgery/scan_local_sizes.py --per-size 3 --time-limit 30 \
  --out experiments/v25-cone-surgery/local-scan-sizes-5.json
# expanded atoms（0729 top triple；expand=1,2）
python research/v25-cone-surgery/local_atoms.py --id scored_0729 \
  --T 193103735206698863,241512523431645633,764650928919770520 \
  --expand 1 --time-limit 120 --out experiments/v25-cone-surgery/atoms-0729-tri-e1.json

# 4) v21 mini puzzle（2 cases / 题 × 25 s）
python research/v25-cone-surgery/mini_surgery.py --top 1 --singles 1 --time 25 \
  --out experiments/v25-cone-surgery/mini-batch-5.json

# 5) accept 路径 self-test（含 verify.py + replay.cjs）
python research/v25-cone-surgery/cone_surgery.py --self-test

# 6) 汇总
python research/v25-cone-surgery/summarize.py
```

## 输入 / 参照

- `data/puzzles.csv`（1,000 题，SHA `b0c70d849eca…`）
- `experiments/v23-next/merged-v23-best-131410.csv`（1,000 题 131,415 步，
  SHA `0ecde72835d3…`）
- `/tmp/frontier/frontier_ledger.csv`：**只**用来按公开 frontier steps 挑最高 gap 的 5 题
  （0729/0610/0771/0218/0269：gap 31/29/28/28/28），不读其 program，不作为求解输入。
