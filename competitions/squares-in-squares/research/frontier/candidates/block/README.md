# 通用倾角块解析扫描（task-1）· 结果说明

本目录是 `research/frontier/block_*.py` 的扫描/构造/认证产物。
方向：**轴对齐 K 行（可做非降偏移 DP）+ 一个 a×b 旋转块（任意 θ）+ 右侧 0/1/2 列整列**，
解析计算容量（floor 计数），二分最小边长 S，显式建坐标，`squeeze.py` L-BFGS 压紧，
`core.certify_arrays`（未改动的官方 v20 metric）认证，然后与基线
`submissions/rectangular_core-score-22.793335259.csv` 逐题比较。

## 一句话结论

- 扫描了 195,447 个设计（K=8..31，d=1..30，θ=15°..45°，cols=0/1/2），
  对 145 个 (K,d) 做二分细化，再对 91 个最接近基线的设计显式构造 + squeeze + 认证。
- **91/91 通过官方认证**；**79 题**的认证 L 比基线略低，但都是 ~1e-6 的
  squeeze 级数值改善，总加权收益只有 **2.989e-6**（逐题 ~3.9e-8）。
- 该家族在 45° 方形菱形上的解析容量与基线**完全重合**（77/145 个 (K,d)），
  且 **beat probe** 表明：对这 77 个 (K,d)，把全部 195k 设计放到 `f = base_f - 0.001`
  的盒子中评估，**没有任何设计达到 n**（最小差 1 个方块）。也就是说这个家族
  不能实质性地超过当前基线（它本身就是基线里 "rectangular/square core" 的同一构造）。
- 没有发现"D 容量够但构造不合法"的案例：91 次构造全部一次合法并通过认证。

## 模型（block_scan.py）

盒 `[0,S]^2`，`S = K + f`，`W = S - cols`：

- `K` 条单位高行带；第 j 行带底边 `y0_j = j + f*q_j/E`，
  `0 <= q_0 <= ... <= q_{K-1} <= E`（非降偏移 DP）。
- 旋转块四角：`(px,py), (px+a c, py+a s), (px+a c-b s, py+a s+b c), (px-b s, py+b c)`，
  `c=cosθ, s=sinθ`；bbox 宽 `a c + b s`、高 `a s + b c`。
- 行带若与块不相交：本行 `floor(W)` 个；相交时取块在该带内的 x 区间 `[lo,hi]`，
  左侧 `floor(lo)` 个、右侧 `floor(W-hi)` 个（越界记 NEG）。
- 容量 `= a*b + cols*K + Σ_j band_count`；`cols` 列在 `[W,S]` 内每列 K 个。
- `min_side` 对 S 二分（`f_lo=0.40, f_hi=0.999`）；screen 在每个 f anchor 上
  `steps×steps` 网格搜索 `(px,py)`，DP 取最优 q。

## 扫描 / 细化 / 构造参数

| 阶段 | 参数 | 规模 | 墙钟 |
| --- | --- | ---: | ---: |
| screen | K=8..31, d=1..30, θ={15,20,25,30,35,40,45}°, cols={0,1,2}, anchors={0.50..0.99 共 11 档}, steps=10, E=4 | 195,447 设计 × 11 anchor | 380.6 s (4 workers) |
| refine | 取 `base_f - est_f >= -0.045` 的 (K,d)，每档 top-8 → 1015 个二分任务, steps=28, E=8, iters=14 | 145 个 (K,d) 有结果 | 29.8 s |
| highf | 全部设计在 f={0.995,0.999,0.9999} 重评 | 0 个新增可胜基线 | 220 s |
| beat probe | 对 77 个"等于基线"的 (K,d)，全部 195k 设计在 f=base_f−0.001 评估 | 0 个达到 n，min shortfall=1 | 122.3 s |
| build | 91 个 finalists（gap > −0.02）: 显式坐标 → squeeze(max_iter=8000, rel0=1e-4) → finalize → certify | 91/91 认证 | 613.0 s |

（screen 的 `steps=10,E=4` 只是下界容量；refine 用 28/8 复核；最终 build 同参数。）

## 结果

- 认证候选：91 个 `.npy`（shape `(n,3)` float64，位于本目录），全部再次独立
  `core.certify_arrays` 通过（与 report 的 L 一致）。
- 改善：**79 题**，`L` 降低 1.4e-8 .. 1.22e-6；加权收益 `Σ (L_base−L)/√n = 2.989e-6`。
  最大的单题加权收益 ~3.93e-8（n=921, 964, 796, 580, 581, ...）。
- 未改善：12 题（均为 gap 在 −0.02..−0.005 的 "接近但没到" 设计，L 比基线高
  7e-5 .. 1.47e-2）。
- 与公开快照 target 的关系：这些题仍落后 target（79 题改善后依然高于 target）；
  target 只用于排序/比较，未导入任何坐标。
- 关键对照：77/145 个 refined (K,d) 的最优 `f` 与基线 `f` 在小数第 5 位内一致
  （如 n=85: 0.742641, n=626: 0.520816, n=921: 0.849243），说明块家族 = 基线的
  45° 菱形 core 构造；其它 (K,d) 上基线更好（用到了 staircase/clipped-row 等更强构造）。

## 文件

- `block_scan.py` — numba 核 + screen/refine CLI
- `block_build.py` — 显式构造、squeeze、finalize、认证（`build` CLI）
- `block_sweep.py` — screen/summary/refine/build/report 编排（多进程）
- `block_highf.py` — f∈[0.995,0.9999] 高锚点探针
- `block_beat.py` — `f = base_f − 0.001` 全设计反证探针
- `block_report.py` — 汇总生成 `report.json`
- `report.json` — 扫描参数、逐 n 候选、认证 (ok,L,why)、基线/目标差、加权收益、耗时
- `improvements.csv` — 79 个改善候选一览（n, L, base_L, target_L, gain, npy 路径, 参数）
- `screen/` — 粗扫 caps；`highf_K*.json` — 高锚点 caps；`refined.json` — 1015 条二分结果；
  `refined_best.json`、`summary.json`、`beat_probe.json`、`build_state.json` 等中间数据

## 复现命令（在 `competitions/squares-in-squares`）

```bash
PY=../../.venv/bin/python
$PY -m research.frontier.block_sweep screen --workers 4 --steps 10 --E 4
$PY -m research.frontier.block_sweep summary
$PY -m research.frontier.block_sweep refine --min-potential -0.045 --top 8 --steps 28 --E 8 --iters 14 --workers 4
$PY -m research.frontier.block_highf probe --workers 2
$PY -m research.frontier.block_highf summary
$PY -m research.frontier.block_sweep build --finalists research/frontier/candidates/block/finalists_batch1.json --min-gap -1 --steps 28 --E 8 --iters 14 --max-iter 8000 --rel0 0.0001 --workers 4
$PY -m research.frontier.block_beat probe --workers 4
$PY -m research.frontier.block_report
```

单题从零复现（示例）：

```bash
$PY -m research.frontier.block_build build --k 25 --d 1 --a 17 --b 17 --theta 45 --cols 1 --steps 28 --E 8 --iters 14
```

## 限制 / 备注

- screen 是**有网格误差的下界**（steps=10、E=4），所以 `est_f` 偏大；refine 28/8
  的结果仍略带 ~1e-5 的离散误差（如 n=626 的解析 f=25.52082 vs 基线 25.520816）。
- 未做非 45° 的局部角度微调（粗扫在 15..45° 的 7 档中 45° 全面占优）。
- 未扩展到左右独立行偏移 / staircase 模型（基线已包含这些构造；本任务指定的
  单序列行偏移 DP 已覆盖不到它们）。
- 全部改善均来自 `squeeze.py` 的 L-BFGS 数值压紧；收益极小，是否并入由 lead 决定。
- 没有修改 `core.py` / `squeeze.py`，没有 git 操作，未读取公开坐标数据。
