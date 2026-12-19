# S2 方向 A：diamond-staircase(7,7) 近失变形（n=131）— 负结果

**结论：没有拿到官方 v20 认证的 131 `< 12` 候选。** 133 近失的 4 个腰（每处
`gap = -0.0502525`）是强局部最优；drop-2 + 局部修复、随机/刚性块 kick、SLP、
把腰整对删掉、drop-4→129 再插 2 等 6 类变形全部没有进入 `< 12` 的可行盆。
`research/s2/results/nearmiss_dev.json` 有全部配置/数字/hash，可用下方命令复跑。

## 事实基线（复核）

- `nearmiss_models.build(S0)`：`diamond_staircase(7,7)` 的 133 块（49 个 7×7
  45° 菱形 + 84 个四角阶梯），`S0 = 7 + 7/√2 = 11.949747468305834`。
  仅 4 对重叠，每对 `-0.0502525317`：`(69,71) (70,72) (129,130) (131,132)`
  = 左/右/下/上四个腰；其余 278 对 gap ≥ 0（其中 16 对 diamond–staircase 接触）。
- `build(12.0)` = S1 的 diamond7 133 模板，可行；drop 2 → 131@12（S1 候选）。
- 133@12 的接触图只有 staircase–staircase 的格点接触；diamond 与 staircase
  之间最小 gap ≈ 0.025。131@12（drop (0,1)）经 SLP `polish` 16 次 LP、0 次接受
  （一阶刚性卡死），即 12.0 是**一阶局部最优**。

## 试过的变形（全部 0 可行 131<12）

所有 relax 都是 `research.frontier.squeeze.relax_at(..., max_iter=30000,
tolE=1e-22)`；`S` 固定，`E≈1e-7` 表示 stuck 的“均匀压缩”局部极小
（约 63 对残余重叠 ~1e-4，遍及整个阶梯格，而不只是腰）。

| # | 家族 | 试验数 | 可行 | 最好 | 说明 |
|---|---|---:|---:|---|---|
| 1 | 133@12 任取 2 块 drop → relax@11.999 | 8778 (全部 C(133,2)) | 0 | E=1.54e-7, minsep=-8.30e-5, L=11.99916, pair (74,131) | lead 已另做过 5 个 S 值同样 0；残余重叠遍布 63 对阶梯接触 |
| 2 | 8 个腰块中取 1/2 块 drop，S0 与 S12 两个起点，S∈{S0,11.955,11.96,11.97,11.98,11.99,11.999} | 456 | 0 | E=1.54e-7, minsep=-7.69e-5 | 从 S0 起点（重叠 0.05 起步）也不行 |
| 3 | 131@12 随机 kick（位置 σ∈{.01,.03,.06,.15,.3}，角度 σt∈{.003,.01,.02,.05,.1}）→ relax@11.999 | 3000 | 0 | E=3.34e-7, minsep=-1.12e-4 | 每次都被吸回同一个均匀压缩盆 |
| 4 | 5 个刚性块（diamond + 4 个阶梯）随机平移/旋转（σ 至 0.5 / 0.1 rad，1/3 带 2 腰 drop）→ relax@11.999 | 600 | 0 | E=1.54e-7 | 块级 kick 也回同一盆 |
| 5 | 28 个腰 drop 对 × 4 个阶梯 × 8 个 ±0.5/±1 平移 → relax@11.999 | 896 | 0 | E=1.55e-7 | 定向解锁腰也无效 |
| 6 | 4 腰子集 drop（C(8,4)=70）×2 起点×3 个 S | 420 | **48**（都是 129 块） | 129 可行 @11.9866–11.99 | 见下“129 spin-off” |
| 7 | SLP polish（`research.frontier.slp.polish_info`）131@12 | 16 LP | 0 accepted | L=12.0→12.0 | 一阶刚性；LP 给的方向不改善 |
| 8 | 从 stuck 131 状态（S=11.999, E=2.66e-7）连做 12 次 relax 重启 | 12 | 0 | E≈2.63e-7 | 不是提前停；是收敛到真局部极小 |
| 9 | 从 stuck 状态直接拿 `slp.lp_step` 线性化修复 | r=1e-5..3e-2 | 0 | ms 变差到 -0.002（r=1e-3） | 线性化在 kink 处失效 |
| 10 | 插 2 块空位扫描（133@12；129@12 drop4；129 squeezed；129@11.99） | 0.06–0.1 网格 × {0°,45°} | — | 0 个可放位置 | 133@12 无空格；drop4 后 129@12 只有那 4 个被 drop 的洞；129 挤到 11.9498 后完全饱和 |

**为什么 local relax 总回到 E≈1.5e-7**：S=12 的 131 是若干条 12 格直线链
（四条贴墙的 12 格列/行）撑满的格点；S<12 时 `relax_at` 把全体按 `S/12` 压
一下，然后 L-BFGS 把压缩量均匀分摊到所有接触（`minsep≈-8e-5`，约 63 对），
这是平方能量和的最优解、也是局部极小。drop 2 块不足以把四条 12 格链同时解锁。

## 129 spin-off（非 dev 目标；不能算改善）

drop 4 个腰块可得到 129 块经 `relax_at` 可行：48/420 组合可行，例如
`S12` 起点 drop `[71,72,129,131]` @11.99 得 129 可行；`squeeze` 到
`L=11.9497863525`，`common.shared_polish` 认证 **ok**：
`L_certified = 11.949786352477755`，hash `f2e64cd3d0a30098`
（`work/nearmiss_129.npy`）。
但 n=129 的基线已经是 **11.881312**（`build(6,8)` 的 diamond-staircase
124/129 族邻居），所以这不是改善，也不属于 dev 目标 `{131,155}`。仅作诊断：
说明“删 4 腰块”的 129 可行族存在，但 129@11.9498 已饱和（0/45° 无插块空位），
插 2 回 131 的路走不通。

## 其它发现 / 给后续的提示

- 公开侧长参考（只读侧长，不读坐标）：n=131 的最好侧长 ≈ **11.9496595880**，
  只比 S0 小 **8.8e-5**。说明近失族确实几乎就是最优；要在 `<12` 上拿到认证
  改善，其实只需要任意 `S<12` 的 131（哪怕 11.9999）。但我们的局部变形都
  没能把 4 个腰同时打开；要突破需要**换接触图**（方向 B/C）而不是近失局部修。
- 一个可试但本轮没时间做的点子：drop 4 腰块得到 129@S0 可行（`S0` 起点也可行，
  11.9866）→ 129 已饱和，但“只 drop 3 个腰块 =130”或非对称改角仍可能；或者
  把 4 个腰的 8 个块**重新分布**（不是插回原位），需要全新的摆法。
- 131@12 的 `relax_at` 在 S=11.999 的 stst 是 `work/nearmiss_best131.npy`
  （hash `c01db0f78b24220c`，131 块，**非法**，仅作局部最优诊断）。

## 复跑

```bash
cd competitions/squares-in-squares
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python \
  -m research.s2.nearmiss_search --mode all --workers 8
```

全量约 89 s（drop2 36 s + bh 33 s + shift 10 s + block 5 s + drop4 3 s +
waist 1 s）。写出 `research/s2/results/nearmiss_dev.json` 与
`work/nearmiss_*.npy`；可 `--mode {drop2,waist,bh,block,shift,drop4,slp,
insert,best131}` 单独跑。

## 文件

- `research/s2/nearmiss_models.py` — 133 近失/S=12 模板、腰索引、drop 工具。
- `research/s2/nearmiss_search.py` — 上述全部家族（可复跑 CLI）。
- `research/s2/results/nearmiss_dev.json` — 配置、数字、hash、耗时、结论。
- `research/s2/work/nearmiss_raw133.npy` — 133@S0（hash 1bd26ce1aebdadf2）。
- `research/s2/work/nearmiss_best131.npy` — 最好近可行 131（**非法**，hash c01db0f78b24220c）。
- `research/s2/work/nearmiss_raw129.npy` / `nearmiss_129.npy` — 129 spin-off
  （raw hash 35055a82cba514ae；认证后 hash f2e64cd3d0a30098）。
- 未写 `work/s2_n131.npy`（无命中；按 lead 约定命中才写 `nearmiss_n131.npy`）。
