# S2 方向 C — Mondrian v2 进度与负结果（2026-12-20，收尾）

范围：只做 dev n=131（目标官方 v20 认证 `L_certified < 12.0`）；不读/未跑 holdout
209/239；只用本仓库自有 `submissions/rectangular_core-score-22.691862509.csv`
+ lead 的 bbox-only 目录（原 `/tmp/pieces_catalog.pkl`，现由 `mondrian2_pieces.build_catalog()` 从自有 CSV 重建到 `work/pieces_catalog.pkl`，已核对逐条相同）；未读任何公开坐标；未改
common.py/PLAN.md/main；未 git commit/push。

**结论：没有找到 n=131 的 L<12 候选。** 所有构造都只到 `total ≤ 130`（S=11.99，
未 polish），`results/mondrian2_dev.json` 中 `improved_certified=false`、
`candidates=[]`；未写 `work/mondrian2_n131.npy`（按 lead 提醒，命中才写
`work/mondrian2_n131.npy`，不写共享的 `s2_n131.npy`）。

## 交付文件

- `research/s2/mondrian2_pieces.py`：自有块重建 + 精确整数单位格填充（辅助库）
- `research/s2/mondrian2_search.py`：4 组搜索、可复跑 CLI
- `research/s2/results/mondrian2_dev.json`：所有数字/配置/耗时
- `research/s2/work/mondrian2_notes.md`：本文件

复跑（从 `competitions/squares-in-squares`）：

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python -m research.s2.mondrian2_search
# 约 80s；写 results/mondrian2_dev.json；无命中时不写 npy
```

## 方法（和 S1 的不同）

S1 的互补模板用 bbox 公式 `floor(...)*floor(...)` 数单位格，看不到块的真实形状、
bbox 内的洞和非整数偏移。本轮用 **`free_lattice_cells(arr, S)`**：对一组实际
tiles，枚举共同单位格晶格偏移 `(ox,oy)∈[0,1)^2`（0.05 步长粗扫 + 0.005 精修），
用 SAT 逐个格判断是否与任何 tile 相交，取最大值。对每个构造的总数
`= 块内 tile 数 + 自由整数格数`，`S<12` 下若能做到 ≥131 就给 `common.shared_polish`
（squeeze → finalize → 官方 v20）并记 `L_raw/L_polished/L_certified`。
（本轮没有达到 ≥131 的配置，所以没有跑 shared_polish 的候选。）

块来源：`(count, w, h, src_n)` 只取 catalog 里最密的 13 块，用 S1 同款
`window_block` 在自有 donor 上以 `(w+1e-3, h+1e-3)` 窗口重建（catalog 是 4 位
小数 bbox 目录，加 1e-3 才能把整块裁回；如 109→109@10.9497、89→89@9.9497、
129→129@11.8813、130→130@11.9112 均核对计数一致）。
池：109, 89, 70, 54, 41, 28, 19, 11（自有 n=11..109 整布局）+ 40@6.828²、
32@6.707×5.707、30@7.707×4.707、26@6.707×4.707、22@5.707×4.707。

## 四组实验与数字（S<12，全部未认证 / 未 polish）

| 实验 | 配置 | 规模 | 最好 total | 最大 S | 备注 |
| --- | --- | --- | --- | --- | --- |
| E0 单块 + 精确整数填充（洞填充） | 13 块各自放角点，S=11.99 | 13 块全扫 | **130** | 11.99 | 109 块 + 21 格 = 130；89+40=129；70+57=127 |
| E1 非互补两子块 + 精确填充 | 13×12 有序对 × 4 角(tr/tl/br/bl) × 6 个 S(grid 11.70–11.99) × 2 位移(0,-0.10) | trials 2440 / feasible 265 / 30s **capped** | **125** | 11.99 | 54@7.851 + 11@3.877 顶左 + 60 格 |
| E2 三子块 + 精确填充 | 13×12×11 有序三元组 × S∈{11.99,11.95,11.90} × 二角(tl/br) + tr | trials 2550 / feasible 354 / 35s **capped** | **124** | 11.99 | 19+41+11 + 53 格（bl/tl/tr） |
| E3 interlock：自有 7×7 45° 菱形(49) + 自有块 + 精确填充 | 6 个 S × 3 种菱形位置 × 13 块 × 4 角 × 3 位移 | trials 2808 / feasible 48 / 4.4s 全扫 | **111** | 11.99 | 菱形 + 11 块 + 51 格 |
| E4 narrowing：每块在自己 bbox 内 squeeze | 13 块，rel0=1e-5，max_iter=1500，max_tries=12 | 全部完成 | — | — | 见下 |

E0 的 109+21=130 复现了 S1 “S<12 最好 130”的界：**用真实 tile 形状 + 全晶格偏移
（含 bbox 内的洞）也没有超过 130**。E1/E2 的对角/三角角落放置大多被 bbox 或
真实 SAT 重叠挡住（feasible 只有 265/354 个），剩下可填的格数远补不到 131。
E3 菱形挖角 interlock 更差（菱形空角被整数格填了 51 个，外部块反而占掉位置）。

### E4 narrowing（唯一有正增益的发现，未形成 131 候选）

13 块里 8 个“整布局块”（109/89/70/54/41/28/19/11/40）完全压不动（gain=0，
它们已各自紧致）；4 个 **矩形块** 在自己 bbox 内被 squeeze 压小：

| block | count | side_before | side_after | gain |
| --- | --- | --- | --- | --- |
| 38:32@6.707×5.707 | 32 | 6.707107 | 6.436177 | **0.270930** |
| 149:30@7.707×4.707 | 30 | 7.707107 | 7.395783 | **0.311324** |
| 149:26@6.707×4.707 | 26 | 6.707107 | 6.436177 | **0.270930** |
| 149:22@5.707×4.707 | 22 | 5.707107 | 5.476571 | **0.230535** |

这些是矩形块（贴边、可压缩），narrowing 有效；但它们本身计数小，组合上界
（E0 里 30 块 + 填充也只有 123）离 131 还差 ~8，未继续做 narrowed-block 的
两/三块组合（时间到点）。若后续要用，建议把 narrowed 块（squeeze 后数组）作为
新池再跑 E1/E2。

## 复跑与验证状态

- 运行：`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ../../.venv/bin/python -m research.s2.mondrian2_search`
  （本轮 79.95s 结束，退出码 0；E1/E2 因各 30/35s 上限 `capped=True`，非全空间穷尽）。
- 未跑：shared_polish / 官方 v20（没有 total≥131 的原始构造）；未跑 holdout；未改提交。
- 局限：E1/E2 在 time cap 处截断，剩余组合可能仍有更大的 total（已见最好 125/124，
  离 131 差 6–7）；E3/E0/E4 完整。E1/E2 的 feasible 判定要求真实 SAT
  `min_sep ≥ -1e-8`。E0 的 `fill` 是按单块在 [0,S]² 内全晶格偏移的最优值。
- 数据边界：catalog 最大 `src_n=208`，未包含 holdout 209/239；所有 src 均在自有
  CSV 中；只读 bbox 元数据，未读公开坐标。
- 复现性补丁（lead）：`mondrian2_pieces.CATALOG_PATH` 改为 `research/s2/work/pieces_catalog.pkl`，
  缺失时由 `build_catalog()` 从自有 CSV 重建（37s，与 /tmp 原表 233587 条逐条相同；
  `work/.gitignore` 忽略该缓存）。
