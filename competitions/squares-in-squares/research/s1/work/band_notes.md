# S1 arm B — 斜带 / 相邻自有布局改拓扑 探索笔记

只读自有 `submissions/rectangular_core-score-22.691862509.csv`（1000 题）与
`experiments/witnesses/tilt_witnesses.tsv`；只做开发集 n=131 / 155，
**未读、未跑 holdout 209/239**，未用任何公开坐标（公开逐题边长只作比较）。

**结论：没有找到 v20 认证 `L_certified < L0` 的候选。** 最佳认证侧长仍严格高于 donor：

| n | L0 | 最佳 L_raw | 最佳 L_polished | L_certified (v20) | certified | improved_certified | gain | score_gain |
|---:|---:|---:|---:|---:|:---:|:---:|---:|---:|
| 131 | 12.0 | 12.000000000027045 | 12.000000000027045 | 12.000000000027045 | true | **false** | −2.70e-11 | −2.36e-12 |
| 155 | 13.0 | 13.000000162583714 | 13.000000162583714 | 13.000000162583714 | true | **false** | −1.63e-7 | −1.31e-8 |

（`gain = L0 − L_certified`，为负；两题都通过官方 v20，`certify_reason = "ok"`，
但按协议 `L_certified < L0` 不成立，不算改善。`work/band_n131.npy`、
`work/band_n155.npy` 保存的正是这两条“可行但未改善”的最佳布局。）

donor：131 `d1c4e422c8a5407a` L0=12.0；155 `ef56061cfaac5260` L0=13.0；
donor CSV SHA-256 `e9675b84b4bf79d7197131c02fe0ac1a0c66cecd068e628a8419fe683e68fb08`。

> 更正：自有 n=154 布局的侧长是 **12.949769**（`22.691862509` CSV），
> 不是 12.9211。12.9211 是 2026-12-16 公开快照里 n=154 的目标边长，仅用于比较。

复跑（赛题目录下）：

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
    -m research.s1.topology_band record          # 重跑全部候选 ~2 min → results/band_dev.json
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
    -m research.s1.topology_band templates       # 仅模板容量检查
```

## 试过什么

### 1. 相邻自有布局 + 插入（主要方向）

对自有相邻布局（131 用 130/129/126；155 用 154）按中心缩放到目标边长
S=12/13，用 SAT clearance raster（step 0.05）枚举候选插入点（角度取
0/22.5/45/67.5°，平方 mod 90°），把单位方块放入 hole，
`relax_at(S+δ)` 后在放大盒里 L-BFGS 去重叠，再做协议配额
`squeeze(rel0=1e-5, rel_min=1e-9, max_iter=6000, max_tries=40)` +
`finalize(2e-12)`。

**n=131，源 n=130（L=11.911191）**

- 最佳 hole（S=12，clearance 负值=重叠）：轴对齐 (11.7,1.3)/(1.3,11.7)/(6.7,6.7)
  ≈ −0.246/−0.253；45° 角部 (11.75,1.45)/(1.45,11.75) ≈ −0.485。
- 扫描：4 角度 × 8 holes × 7 个放大 `sg ∈ [12.0,12.3]`，43 次 relax+squeeze 成功。
  - 最好 **12.0000092**：θ=67.5°，插入 (1.45,11.75)，sg=12.2。
  - θ=22.5/45/67.5° 的角部插入都收敛到 ≈12.0000；中心 (6.7,6.7,0°) 只到
    12.1047–12.1439；角部轴对齐到 12.1047–12.1138。
  - 细化：fine squeeze（rel0 1e-6→1e-8，rel_min 1e-12/1e-13/1e-14）→
    12.000004411；SLP polish（500 iters）→ 12.000004410；
    `common.shared_polish` → **L_certified = 12.000004381960443**（certified ok）。
  - 结构观察：relax 后插入块变成轴对齐并补在顶行缺口，形成完整 12 块顶行
    （x=0.5…11.5）→ 侧长被这条链强制为 12.0；所有角部插入都是同一临界图。

**n=131，源 n=129（L=11.881313），插 2 块（beam）**

- 确定性 beam：每步对当前 state 缩放至 S=12 → hole_table top-3 × 4 角度 ×
  sg∈{12.0,12.06,12.12} → repair → 按 L 保留 beam=5。
- step1 最好 130 布局 = 11.9330294；step2 最好 = **12.000000000027045**
  （certified ok，L_raw=L_polished=L_certified，仍 >12）。墙钟 50.5 s（≤300 s）。
- `band_n131.npy` 用的就是这条（L_certified 最小的 131 候选）。

**n=131，源 n=126（L=11.742641），插 5 块（beam）**

- beam=3、3 角度、top=2、sg∈{12.0,12.08}，5 步：各步最好都是 12.000000–12.0000006，
  最终 **12.000000000027077**（certified ok）。墙钟 40.7 s。

**n=155，源 n=154（L=12.949769）**

- 最佳 hole（S=13）：轴对齐 (2.55,12.45)=−0.127、(0.4,12.45)=−0.137、…；
  45° 角部 (2.4,12.6)/(0.35,12.65)=−0.357。
- 角部 0.8 rad 插入 (2.45,12.5)，sg=13.1：squeeze → 13.0000002227；
  fine squeeze → 13.000000162657；SLP → 13.000000162584；
  `shared_polish` → **L_certified = 13.000000162583714**（certified ok）。
- 45° (2.50,12.50,π/4)，sg=13.1 → 13.000002882；SLP → 13.000002878。
- 轴对齐角部 (2.56,12.44,0)，sg=13.1 → 13.060326。
- 小范围扫描（θ∈0.62..0.95，位置 2.35..2.65×12.35..12.65，sg 13.04..13.15）：
  有效记录里最好 13.00000022（θ=0.8, (2.45,12.5), sg=13.1）。
  （第一轮 sweep 脚本把 best 初始化为 9.0，比较 `S2<9` 永远为假，输出被丢弃；
  已用修复后的脚本重做小网格，上表数字均为单独复算/认证过的点。）
- 未做完：源 153/152/150 的 2+ 块插入（时间到，按协议不再追加）。

### 2. 从插入态做 LNS 修复（full-quench）

- 12.000004410（130 角部插入态）→ `lns.run(seed=2, quench_mode='full', 90 s)`：
  297 trials / 260 relaxed / 7 次严格改进，逐步 12.00000441 → 12.000000007019
  （g_mirror 2、rigid_region 2、g_scale、band_angle、g_translate），仍 >12。
- 12.000000000027（129 beam 态）→ `lns.run(seed=2, full, 90 s)`：233 trials /
  202 relaxed / 0 improvement，停在 12.000000000027。
- 13.0000001626（154 角部插入态）→ `lns.run(seed=1, probe, 60 s)`：2468 trials /
  0 relaxed（probe 的 2e-6 相对缩小门在这条临界图上过不去）；无变化。

（这些 LNS 只是「插入后修复」尝试，不是新的认证改善；未计入 `band_dev.json`
的正式候选记录，属于开发探索开销。）

### 3. 模板容量检查（负结果）

- 45° diagonal-strip `_strip_specs`：侧长 <12 时最大容量 **129**（side 11.914214）；
  侧长 <13 时最大容量 **153**（side 12.914214）→ 纯斜带装不到 131/155。
- 历史 tilted-band witnesses（`experiments/witnesses/tilt_witnesses.tsv`，736 条）：
  n=131 的最小 critical side = **12.102682**（k=12, deg=9.4623, phase=0.13038,
  first=3, last=12）；n=155 的最小 = **13.0**（k=13, 45°, phase=0.10660, first=11, last=12）。
  → 现有斜带 witness 表在 donor 侧长下也装不满 131/155。
- 未做：任意角度 tilted-band 的稠密重新扫描（历史 witness 表已覆盖到临界角）。

## 观察与下一步（供 lead 判断）

- 所有插入路径都把侧长顶到**恰好的临界值** 12.0 / 13.0（而不是 11.99x）：
  131 出现完整 12 块轴对齐顶行；155 角部插入后同样是临界接触图。
  squeeze 无法降下去是因为该接触图的临界侧长就是 12/13，不是数值没压到位
  （fine squeeze 只是把 12.0000044 → 12.000000000027）。
- 要 `<L0` 需要改变接触图本身：例如 11×11 grid + 10 块倾斜边界
  （或 12×12 + 11 块），或 two-band / 多断层拼接；本轮未实现。
- 未触及 holdout；按协议“开发两题无 v20 认证提升即停止”，不进入冻结检验。

## 文件

- `research/s1/topology_band.py` — 可复跑实现（hole table / beam / repair /
  fine squeeze / SLP / shared_polish / 模板容量检查 / record CLI）。
- `research/s1/results/band_dev.json` — 全部候选的 L_raw / L_polished /
  L_certified / hash / 参数 / wall time / 模板检查。record 实测 wall time：
  131 beam129_2 41.7 s（正式 B 臂）、beam126_5 33.4 s、ins130_corner_18deg 0.7 s、
  ins130_center 0.5 s；155 ins154_corner_46deg 0.8 s（正式 B 臂）、
  ins154_corner_45deg 0.23 s、ins154_axis_corner 0.24 s。全部 ≤300 s。
- `research/s1/work/band_n131.npy`, `band_n155.npy` — 最佳认证（未改善）数组。
- 中间件（`band_tmp_*`、`band_sweep*`、`band_beam*`、`band_record.log` 等）
  已删除；数值均汇总进 `band_dev.json` 与本笔记。
