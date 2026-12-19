# S1 预注册协议（2026-12-20，正式运行前固定）

本文件在开发对照正式运行**之前**写定。预算、种子、成功标准、对照臂与共享后处理
在开发集上不再调整；开发集未通过则直接停止，不追加种子。

## 问题与范围

- 族：`n = k^2 + k - 1`。开发集 `D = {131, 155}`；冻结方法后的检验集
  `H = {209, 239}`；`{341, 379}` 保留不跑。
- 基线 donor：`submissions/rectangular_core-score-22.691862509.csv`
  （官方 v20 本地认证 22.691862509；未上传 Kaggle）。
  - 文件 SHA-256：`e9675b84b4bf79d7197131c02fe0ac1a0c66cecd068e628a8419fe683e68fb08`
  - n=131 donor 数组 SHA-256 前 16 位：`d1c4e422c8a5407a`，`L0 = 12.0`
  - n=155 donor 数组 SHA-256 前 16 位：`ef56061cfaac5260`，`L0 = 13.0`
  - 数组哈希为 `float64 (n,3)` 连续 `(x,y,angle)` 的 SHA-256 前 16 位。
- 只使用本仓库自有布局；公开快照只按侧长排序与汇报差距，不读取坐标，不导入
  任何公开布局。开发集以外不读布局、不调参。

## 成功标准

候选必须经**未修改的官方 v20 评分器**（`core.certify_arrays`，按 `repr(float)`
写出的十进制文本逐题认证）返回 `ok`，且 `L_certified < L0`（严格小于，数值
留 `1e-9` 以上的余量；实际只接受严格下降且认证通过的结果）。
开发集任一题通过才冻结方法并检验 H；D 两题都无认证提升即停止。

## 两条对照臂（同 donor、同题、同 CPU 上限）

每（题，臂）单进程、`OMP_NUM_THREADS=1`/`OPENBLAS_NUM_THREADS=1`，主搜索/构造
墙钟上限 **300 s**。同一份 donor 数组作为起点。

- **A（现有 LNS 对照）**：`research.frontier.lns.run`，`seed=1`，`mode='lns'`，
  `kinds=None`（全部 23 种移动），`quench_mode='probe'`，
  `rel_probe=2e-6`，`probe_max_iter=2000`，其余为 `lns.run` 的冻结默认
  （`deep_rel0=1e-5`, `deep_rel_min=1e-9`, `deep_max_iter=6000`,
  `deep_max_tries=40`），`polish_on_improve=False`，`budget_s=300`。
  记录返回的 `Lbest` 作为 A 的**原始布局**侧长。不追加种子。
- **B（新拓扑构造）**：本仓库自有布局出发的可改变拓扑的构造（Mondrian 式
  拼合 / 斜带 / 相邻自有布局加块等，以最终冻结的一种为准），其构造与修复搜索
  的墙钟同样不超过 300 s。原始构造布局的侧长记为 B 的**原始布局**侧长。

## 共享后处理（两臂相同，只做一次）

对每条臂的原始布局（不论是否已优于 L0）执行同一个函数
`common.shared_polish`：

1. `research.frontier.squeeze.squeeze(x, y, t, rel0=1e-5, rel_min=1e-9,
   max_iter=6000, max_tries=40)`；
2. `research.frontier.squeeze.finalize(..., tol=2e-12)`；
3. `core.triage_ok` 后调用 `core.certify_arrays`（官方 v20 literal 路径）。

记录 `L_raw`（后处理前）、`L_polished`（squeeze/finalize 后）、`L_certified`
与是否 `ok`；`certify_reason` 原样保留。

## 记录与复现

每个正式 run 写 `research/s1/work/<arm>_n<n>.json`，包含：donor SHA/数组哈希/
L0、臂配置（含种子/预算）、原始布局哈希与 `L_raw`、后处理参数与耗时、最终布局
哈希、`L_certified`、`(L0-L)/sqrt(n)`、墙钟时间。候选数组存
`research/s1/work/<arm>_n<n>.npy`。汇总脚本 `research/s1/summarize.py` 读这些
JSON 生成 `research/s1/results/dev.json` 与报告表。

## 冻结与检验

D 通过（至少一题认证 `L < L0`）后：冻结 B 的方法/参数/预算与 A 配置，写
`research/s1/FREEZE.json`（记录方法、参数、代码文件 SHA-256），再用同一配置
在 H = {209,239} 各跑一次（A 预算 300 s，B 同预算；同共享后处理）。H 不调参、
不追加种子。至少一题 H 认证改善才考虑第三批 {341,379}（本轮不跑）。

## 判定与归档

- 只有官方 v20 认证的逐步下降才称为改善；未认证的 `L_raw`/`L_polished` 只作
  诊断，不写入提交或 best。
- 本轮不改 `main`、`submissions/latest.json`、模拟器默认或 Kaggle 提交；
  不会 `git push`。通过验收的单项改动与复现记录整理回
  `research/squares-roadmap` 路线分支（本地提交）。
