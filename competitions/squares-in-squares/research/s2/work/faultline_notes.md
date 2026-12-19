# S2 方向 B：staircase fault（k² 轴对齐 + k−1 倾斜）负结果

日期：2026-12-20（约 20 分钟时间盒）
范围：dev 131/155 only；未读/未跑 holdout 209/239、保留 341/379。
文件：`research/s2/faultline_models.py`、`research/s2/faultline_search.py`、
`research/s2/results/faultline_dev.json`（5 条 run 记录）。
**结论：无 v20 候选，无 `work/s2_n131.npy` / `faultline_n131.npy` 产出。**
（按 lead 04:39 消息，候选文件名本应写 `work/faultline_n131.npy`；没有命中，未写。）

## 模型

k×k 轴对齐单位格（中心 `(i+0.5, j+0.5)`）按 `i+j` 切成两块：

* A = `{i+j ≤ cut_a}` 平移 `(−a,−a)`；B = `{i+j ≥ cut_b}` 平移 `(+a,+a)`；
* `cut_a < i+j < cut_b` 的对角带删掉，作为走廊；bbox 边长 `k+2a`
  （`a=0.5` 恰为 `k+1`，`a<0.5` 才是 `<k+1`）。
* 走廊里放任意角度单位方块：候选中心点阵 × 角度集合；**四轴 SAT**
  判合法（候选方块两轴 + 轴对齐格 x/y 两轴 + bbox）；冲突图最大独立集用
  `scipy.optimize.milp`（HiGHS）求。

复跑（在 `competitions/squares-in-squares`，`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`）：

```bash
../../.venv/bin/python -m research.s2.faultline_search scan \
  --k 11 --cut-a 10 --cut-b 11 --shift 0.5 --step 0.05 --deg-step 2.5
../../.venv/bin/python -m research.s2.faultline_search pack \
  --k 11 --cut-a 9 --cut-b 11 --shift 0.48 --step 0.2 --deg-step 45 \
  --time-limit 20 --certify --L0 12.0
../../.venv/bin/python -m research.s2.faultline_search pack \
  --k 12 --cut-a 10 --cut-b 12 --shift 0.5 --step 0.25 --deg-step 45 --time-limit 20
```

## 关键几何事实（精确 SAT）

1. **保留全部 121 块（cut_a=10, cut_b=11）**：a=0.5 时自由区恰为
   `p+q ∈ {11,12}` 的 23 格“砖砌阶梯带”（每行 2 格、逐行左移 1 格）。
   对中心 0.05 格点 × 角度 0.5°–87.5°（步 2.5°）穷举，**0 个合法倾斜方块**
   （`runs[0].total_legal=0`）。a<0.5 时该带被撕成不连通的
   `(1+2a)×2a` 小口袋（a=0.45: 1.9×0.9），只能放轴对齐 1×1，倾斜方块宽
   ≥1 → 放不进。**所以 lead 的“只放得进 6–8 块”在这套精确 SAT 下复现为
   0 块（a=0.44..0.5 全 0）**；若 lead 的粗测得 6–8，可能是用了更宽的
   删带（cut_b−cut_a≥2）或中心/角度判定不同。
2. **删 1 条对角带（cut_a=9, cut_b=11；110 块轴对齐）**：自由区为 34 格
   3 宽阶梯带。45° 候选 190 个（0.2 格点），MILP 最优只选 **14 块**
   → 110+14=**124**（a=0.48 与 0.5 同）；离 131 差 7。
   （a=0.5 时用 0.1 格点、15°–75° 每 5° 的混合 MILP 有 2327 候选，
   25s 内 HiGHS 无 incumbent：`status=1`，未得界。）
3. **删 1 条带、cut_a=8, cut_b=10（111 块轴对齐）**：混合角度 MILP
   （15°–75° 步 5°、0.2 格点、不含轴对齐候选）最优 **13 块** → 124。
4. **同一 3 宽带混轴对齐 + 倾斜（a=0.48；11 个轴对齐候选 + 1820 倾斜候选）**：
   25s 内无 incumbent（status=1，未得界），未继续。
5. **155（k=12, cut_a=10, cut_b=12；132 块轴对齐；需 23 倾斜）**：
   45°-only MILP（0.25 格点）最优 **16 块** → 132+16=**148**（a=0.48/0.5 同）。
   离 155 差 7。
6. 155 保留全 144 块（cut_a=11, cut_b=12）的自由区同 131 第 1 条：
   2 宽砖砌带，预期同样放不进倾斜方块（未单独穷举）。

## 走过的弯路（作废数字）

最早原型 `legal_mask` 只对“候选方块自己的两条轴 + 轴对齐格的 x/y”做了
`|dx|<h+0.5 & |dy|<h+0.5`，但漏了把**轴对齐格在候选轴上的投影半径 h**
（写成 0.5），于是谎报了 a=0.42..0.48 的“10–14 个合法倾斜方块”。
按它构造 a=0.44（121+10）：`side=11.88`，但 `core.min_sep=-0.177`；
`shared_polish` 后 squeeze 到 `L_polished=12.0000479`、v20 认证
`L_certified=12.0000479`（certified 但 >12.0，是变差）。
**该批数字全部作废**，`faultline_models.legal_mask` 已改为完整四轴 SAT
（含候选轴上的 cell 半径 h）。修正后所有 a≤0.48 的“命中”都消失。
`faultline_search pack --certify` 目前只会在 `min_sep > -1e-6` 且
`L<L0` 时才走 `shared_polish`；上述 a=0.44 的废解不会再被当作候选。

## 判断与后续

* 纯“对角两半平移 + 删带”在 a∈[0.44,0.5] 的容量上限远小于 131：
  不带删除 0 倾斜；删 1 带 14；删更多带时自由区变大，按面积计数需
  `删 d 格 + 放 10+d 块`（如 d=21 → 100+31）——但自由区形状由两条平行
  阶梯带决定，宽度只有 3–5 格，单位方块在斜带里排布效率低（45° 最优装
  一条链 ~14 块/34 格），要 21 块需约 50 格自由区，就要 d≈18+，而
  a≤0.5 的 bbox 面积只给 144。**此族基本可判定不可行**（除混排/自由角度
  未穷尽的 MILP 上界外）。
* 若还要继续 faultline 族：换**非直对角**断层（深齿/多折线/水平+竖直复合，
  局部挖 2×2 口袋），或把 `a=0.5` 的 23 格砖带做“局部加宽”（再删 2–4 格
  换 2–3 个倾斜位），再用 `squeeze` 压到 <12。本轮时间盒内没做。
* 未写任何候选到 `work/s2_n131.npy`；`submissions/main`、`common.py`、
  `PLAN.md` 均未改；无 commit/push。
