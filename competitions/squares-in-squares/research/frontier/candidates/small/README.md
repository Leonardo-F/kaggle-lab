# task-5：小 n（≤324）公开目标边长定向搜索与修复 · 结果

baseline = `research/frontier/round1/merged_round1.csv`（score 22.735798820）
targets = `research/frontier/reference/small_targets_2026-12-19.json`（105 个 n，只读目标 L）
扫描前：105 题全部高于目标，加权差距 `Σ(L−target)/√n = 0.168002`。

## 结果（一句话）

- **固定目标边长的定向搜索：10,274 次尝试 → 0 次可行**（grid / shrink / LNS / grow 四种起点，均为目标边长上的 `pressure` L-BFGS 或 `relax_at`，再做 LP repair + finalize）。
- **从 round1 基线出发的 LNS/跳盆扫描（任务建议方向 c）有效**：3 轮共 270 个 job、399 s，**9 题**（去重后取最优）认证改善，加权收益 **0.001642594**；其中 2 题（n=129、153）已被 `candidates/local/lns2` 的更优结果超过，**本组独占 7 题，收益 0.0013666**。
- 加权差距从 0.168002 降到 0.166359（本组最好逐题取优）；9 个改善都通过 `core.certify_arrays`，npy 在 `candidates/small/`。

## 9 个认证改善（相对 round1 基线）

| n | L_old | L_new | target | 距 target | gain=(ΔL)/√n | 备注 |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 107 | 10.858931078 | **10.851030339** | 10.846667193 | 0.00436 | 0.000764 | 比 local/lns2 的 10.858901 更好 |
| 198 | 14.591811478 | **14.584464914** | 14.571428571 | 0.01304 | 0.000522 | |
| 129 | 11.888523271 | **11.885637237** | 11.870013850 | 0.01562 | 0.000254 | local/lns2 更好(11.881468)，合并请用其 |
| 181 | 13.977621428 | **13.977012333** | 13.950819531 | 0.02619 | 0.000045 | |
| 153 | 12.881823685 | **12.881552958** | 12.870013850 | 0.01154 | 0.000022 | local/lns2 更好(12.881335)，合并请用其 |
| 172 | 13.619256914 | **13.618998651** | 13.614689853 | 0.00431 | 0.000020 | |
| 297 | 17.741073385 | **17.740976758** | 17.739455512 | 0.00152 | 0.000006 | 最接近 target 的一题 |
| 237 | 15.913032141 | **15.912949480** | 15.893805581 | 0.01914 | 0.000005 | |
| 261 | 16.684472257 | **16.684395150** | 16.671025213 | 0.01337 | 0.000005 | |

（逐条记录、certified (ok,L,why)、npy path 都在 `report.json`。）

## 试验明细（含失败方向）

| 阶段 | 设置 | 尝试/job | 耗时 | 结果 |
| --- | --- | ---: | ---: | --- |
| target-side pilot（top6：131,108,154,209,155,50） | grid / shrink / lns / grow，各 80 次，8 workers | 1,920 | 24.3 s | **0 hit**；best `min_sep`：grid −0.036..−0.081；shrink/lns/grow −0.0035..−0.0056 |
| target-side batch（top12） | 同上，各 200 次（25 s 上限），8 workers | 8,354 | 153.9 s | **0 hit**；best_sep 最好 −3.47e−3（n=155 lns） |
| LNS round1（全部 105 题） | 1 seed，10 s/题，probe quench，8 workers | 105 jobs | 153.4 s | 8 改善，gain 0.000891 |
| LNS round2（top30） | seeds 2,3，12 s，60 jobs | 60 jobs | 100.3 s | 0 改善 |
| LNS round3（全部 105 题） | 新 seed 4，10 s/题 | 105 jobs | 145.2 s | 6 改善，gain 0.001601 |
| post-LNS target 探针 | 8 个改善布局缩到 target 后 `relax_at(target)` | 8 | — | 全部失败（E=2e−6..4e−4，min_sep=−5.7e−4..−3.1e−3）；LP repair 回到高于 LNS 结果的边长 |
| 解析构造重扫 | clipped/core/tilt sweep，k=8..17 | — | 11.7 s | 0 target hit；对基线仅 ~1e−8 级改善 |
| shrink+noise+repair 早测 | n=131/108/41/50 各若干次 | ~30 | — | 全部回到基线边长（12.000 / 10.950 / 6.9498 / 7.6009） |

**target-side 失败的定量诊断**：`grid` 随机起点在目标边长下离可行最远（`min_sep` ~ −0.014..−0.096）；
从基线缩放/扰动出发的 `shrink`/`lns`/`grow` 往往能到 `min_sep ≈ −0.004`（还差 0.004），
`relax_at` 的 L-BFGS 在此停住（E ~ 1e−4..3e−3），固定角度 LP repair 只能回到基线边长
（例 n=131：修复后 12.000/12.0007 > 目标 11.94966）。因此"目标边长起点的局部修复"在这个差距下没有命中；
真正有效的是从基线出发的 LNS 扰动（`lns.run`, probe quench），它把部分题的布局换到了新盆地。

## 复现（`competitions/squares-in-squares`，`PY=../../.venv/bin/python`，`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`）

```bash
$PY -m research.frontier.small_targets run --workers 8 --ns top6 \
    --grid 80 --shrink 80 --lns 80 --grow 80 --seconds 30 --maxiter 800
$PY -m research.frontier.small_targets run --workers 8 --ns top12 \
    --grid 200 --shrink 200 --lns 200 --grow 200 --seconds 25 --maxiter 800
$PY -m research.frontier.small_targets lns --workers 8 --ns all --seeds 1 --budget 10
$PY -m research.frontier.small_targets lns --workers 8 --ns top30 --seeds 2,3 --budget 12
$PY -m research.frontier.small_targets lns --workers 8 --ns all --seeds 4 --budget 10
$PY -m research.frontier.small_report
```

## 文件

- `../small_targets.py`：target-side attempt（grid/shrink/lns/grow）与 LNS 扫描 CLI
- `../small_report.py`：汇总 report.json
- `report.json`：配置、target_side 与 LNS 各轮统计、逐题改善、certified (ok,L,why)、gap
- `report_target_attempts_pilot.json`, `report_target_attempts_top12.json`：target-side 尝试
- `report_lns_round1.json`, `report_lns_round2.json`, `report_lns_round3.json`：LNS 各轮
- `n*.npy`：14 个已认证候选（含重复 n 的不同轮次；`report.json` 里给出每个 n 的最优）

## 备注 / 限制

- 我们的改善都来自 LNS 在**基线自己边长附近**的扰动 + quench（probe 模式），不是固定 target 边长的
  成功；固定 target 边长的那部分 0/10,274。
- 与 `candidates/local/lns2` 重叠：n=129（local 11.881468 更好）、n=153（local 12.881335 更好）；
  合并时请逐题取最优。n=107 我们 10.851030 优于 local 的 10.858901。
- n=297 距 target 只差 0.00152；n=172 差 0.00431；n=107 差 0.00436。
- 未改 core.py / squeeze.py / 前三轮候选；未 git commit；未读公开坐标（target 仅作目标数值）。
