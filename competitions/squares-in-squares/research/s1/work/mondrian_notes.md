# S1 arm B — Mondrian 拼合探索笔记（in progress）

只读自有 `submissions/rectangular_core-score-22.691862509.csv`（1000 布局），
未读/未跑 holdout 209/239，未用任何公开坐标。所有实验在开发集 n=131/155 上。

## 当前状态（阶段汇报）

**尚未找到 v20 认证 L<L0 的候选。** 已完成若干模板的失败排查，见下。

## 已确认的 donor 结构事实（自有布局）

- n=131 / 155 donor 都是纯轴对齐 grid（11×11 + 右列 10；12×12 + 右列 13；13×13 缺 14 格）。
- n=109 (10.9497): 7×7 45° diamond (49 块, bbox 9.8995) + 60 轴对齐。
- n=124 (11.6569): 8×8 45° diamond (64, bbox 11.3137) + 4 个角部阶梯三角形各 15 块（60）。
- n=126 (11.7426): 37 旋转（-45° 核 + 少量小倾角）+ 89 轴对齐。
- n=128/129/130: 斜带 (128:44 rot, 129/130:28 rot，130 为 2×14 45° 带=28 块) + 阶梯三角形轴对齐。
  n=130: 轴对齐 102 块；左侧行 y=0.5..8.5 (10,8,7,5,5,3,3,2,1)，右侧行 y=2.411..11.411 (x offset 0.411)。
- n=174 (13.7071): 有一个 **tight 10×10 子块含 89 块**（从 n=174 的 10×10 窗口中切出，bbox 恰 10×10）。

## 试过但失败的模板（负结果）

1. **n=174 的 89 块 10×10 子块 + L 形 44 单位格 → S=12 时共 133 块**
   （放右上 [2,12]²，左下/底边 L 形 44 格）。
   - 丢掉 2 格得 131 块 @ S=12；`squeeze` 从 12.0 直接停住（0.1–0.4s, S=12.000000），
     一步都压不动；从 12.2/12.3 等放大起点也回到 12.0。→ 该拼法在 12.0 处刚性锁死。
2. **7×7 45° diamond (49, bbox 9.8995) 居中于 12×12 + 84 轴对齐单位格 = 133**
   - 丢 2 格 → 131 @ S=12；squeeze 从 12.0 / 12.27 / 12.46 都收敛到 **恰 12.000000**
     → 该模板的几何极限就是 12，不能改善。
3. **放大 donor 再插 1 块**：n=124..130 按中心缩放让 side→12（11.97..11.99），
   扫 50×50 个整数格偏移，无可放下的轴对齐单位格；n=130 在原 L=11.911 下扫
   37 个角度 × 0.06 网格，也无可行倾斜块位置。→ 直接“加一块”不可行。
4. **纯互补对角模板**：A 左下 wA×hA、B 右上 wB×hB（wA+wB=S, hA+hB=S）、
   两剩余矩形用整数单位格填。用我的窗口目录（仅部分 donor）对称块扫描最高 126；
   lead 的全 catalog 扫描最高也只到 130（S<12）。→ 纯互补不够。
5. 整数角部子块扫描：旋转 donor 的整数 bbox 角部子块全部是纯 grid（density=1.0）；
   非整数 bbox 才能拿到带旋转的块。

## 进行中

- 用 lead 的 `/tmp/pieces_catalog.pkl` 做非互补/带中央区/三块/interlock 的组合搜索。
- 思路：n=130 布局差 1 块 —— 替换其角部子块为同 bbox 更密的子块，或三块 + 中央网格，
  或把 n=174 的 10×10/7×7 稠密块与 n=130 的带/三角形组合。
- 可复跑脚本将写到 `research/s1/topology_mondrian.py`，结果 JSON 写到
  `research/s1/results/mondrian_dev.json`。

## 复现环境

赛题目录: `competitions/squares-in-squares` (worktree research/squares-roadmap)
`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python`

## 最终结果（2026-12-20 03:40，收尾）

`research/s1/topology_mondrian.py` 可复跑，`results/mondrian_dev.json` 已写。
**结论：3 个 n=131 新拓扑构造都通过官方 v20 认证（合法），但 L_certified 都
是 12.000000000... 微大于 L0=12.0，`improved_certified=False`；没有达到 L<L0。**

| candidate | L_raw | L_polished | L_certified | certified | improved |
| --- | --- | --- | --- | --- | --- |
| diamond7 (49 diamond + 82 单位格) | 12.000000000 | 12.000000000 | 12.000000000026425 | True | False |
| block174 (n=174 的 89-tile 10×10 块 + 42 单位格) | 12.000000000244 | 12.000000000244 | 12.000000000270807 | True | False |
| complement150_149 (6×4 块 23 + 5×8 块 40 + 68 单位格) | 12.000000001238 | 12.000000001238 | 12.000000001264752 | True | False |

哈希（raw_hash / final_hash）：
- diamond7: `5d39178fc20fcf41` → `08cbeba181271c0c`
- block174: `94f367f4e58716ce` → `65fb739a2affea36`
- complement150_149: `ec555bc1e360823e` → `9be901be9986b6e5`
donor n=131 hash `d1c4e422c8a5407a`, L0=12.0, donor CSV SHA 与 PROTOCOL 一致。

`squeeze` 后的 L 与 raw 完全一样（0.3s 内结束）——全部在 S=12 处接触锁死。
候选合法性都过 `triage_ok`、`finalize_ok`、官方 v20 `certify_reason='ok'`。
没有写 `work/mondrian_n131.npy`（只有通过 L<L0 的候选才该写）；raw 数组存于
`work/mondrian_raw_{diamond7,block174,complement150_149}.npy`。

### 复跑

```bash
cd competitions/squares-in-squares
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python -m research.s1.topology_mondrian
# -> research/s1/results/mondrian_dev.json + work/mondrian_raw_*.npy
# 每个候选 shared_polish 约 0.3s，全程 <2s（不含 numba 首次编译）
```

### 其它尝试（未进 JSON 的小实验）

- MILP（scipy.optimize.milp）：把 7×7 diamond 固定在 S=11.95，用 0.1 步长全部整数格
  偏移做候选，最大独立集只装到 66 个单位格（需要 82）；S=12 的 84 格成立是因为
  12×12 整数格有 144 个候选格，S=11.95 只剩 11×11 候选格（外圈整行/列放不下）。
- lead 的 `/tmp/pieces_catalog.pkl`（233,587 条、10,426 个 bbox）做互补对角模板：
  S<12 严格意义下没有 ≥130 的组合（0 个）；只有 S=12 恰好的 131 组合
  （即上表 complement150_149 这一族，例如 6.99×4.0(23)+5.0×8.0(40)+68）。
  也就是说 catalog 级互补模板的极限是 130（与 lead 一致）。
- 与 lead 目录数字有出入的块（如 catalog 171 的 8.05×6.0=47）用任意窗口
  重找只得到 46（tight bbox 8.011×6.0），所以按任意窗口更保守重建。
- n=155 没有探索（时间不够）；同一套模板没有在 155 上跑。

### 判断

Mondrian 两角拼合 + 整数格填充在 S<12 时对 131 差 1 块；到了 S=12 又因
axis 格/已 squeeze 的块接触锁死，`squeeze` 一步都进不去。要超过 12 需要
非整数互补的 interlock 或先对子块做 narrowing（把块在自己的 bbox 里再压小），
本轮没有找到可用的实例。
