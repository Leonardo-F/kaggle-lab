# task-6：round2b 基线下的小 n LNS 续扫 + twisted n>324 · 结果

baseline = `research/frontier/round2b/merged_round2b.csv`（官方认证 22.699788945；之前的
round2 = 22.703631303）。
targets = `research/frontier/reference/small_targets_2026-12-19.json`（105 个 n，只读目标 L）。
扫描前 round2b 下 105 题仍全部高于 target，加权差距 `Σ(L−target)/√n = 0.1465168`。

## 结果（一句话）

**33 个认证改善（去重后逐 n 取最优），总加权收益 0.002676905**：
- **n≤324 目标题：14 题，收益 0.001174126**（target gap 0.1465168 → 0.1453427）；
- **n>324 twisted n：19 题，收益 0.001502779**（对 round2b 基线，非 target 题）。
- 所有候选都在本目录（71 个 npy：各轮 saved 含重复 n；`report.json` 的 `improvements` 给每 n 最优）且
  `core.certify_arrays` **71/71 ok**；只保留严格优于 round2b 的（r1 里对 round2 的 23 个 saved
  中有 8 个因 round2b 已更好而自动剔除）。
- `carried_from_task5` 为空：round2b 已吸收 task-5 遗留的全部候选。

## 轮次 / 预算（全部 probe quench，8 workers，`small_targets.py lns`）

| 轮 | baseline | ns | seeds | 预算 | jobs | 耗时 | 该轮 saved / gain |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| r1 | round2（当时新 baseline；之后按 round2b 过滤） | all 105 | 1,2 | 12s | 210 | 331.9 s | 23 / 0.002359 → 对 round2b 有效 15 条（9 个 n） |
| r2 | round2b | all 105 | 3,4 | 12s | 210 | 337.4 s | 22 / 0.001739 |
| r3 | round2b | top30 | 5,6 | 15s | 60 | 123.2 s | 7 / 0.000261（全部与 r1/r2 重叠，但其中 n=206 更优） |
| twisted | round2b | 113 个 n>324 twisted | 7 | 10s | 113 | 260.5 s | 19 / 0.001503 |
| 合计 | | | | | **593 jobs** | **1053 s** | **33 个 n / 0.002676905** |

（attempts_total 43,628；twisted ns 来自 `candidates/local/report_lns_twisted_probe.json` 的 config ns 中 n>324 的 113 个。）

## n≤324 的 14 个目标题改善（相对 round2b）

| n | L_old | L_new | target | gain |
| ---: | ---: | ---: | ---: | ---: |
| 53 | 7.826507013 | **7.823702413** | 7.822875656 | 0.000385 |
| 152 | 12.853105168 | **12.849373742** | 12.830718801 | 0.000303 |
| 204 | 14.827194663 | **14.824952705** | 14.802436041 | 0.000157 |
| 107 | 10.851030339 | **10.850114180** | 10.846667193 | 0.000089 |
| 236 | 15.887031096 | **15.885870063** | 15.861934391 | 0.000076 |
| 270 | 16.977621432 | **16.976746024** | 16.926919632 | 0.000053 |
| 206 | 14.887029051 | **14.886575822** | 14.860133427 | 0.000032 |
| 178 | 13.853078019 | **13.852731349** | 13.846667193 | 0.000026 |
| 297 | 17.740964283 | **17.740713563** | 17.739455512 | 0.000015 |
| 129 | 11.881468041 | **11.881312505** | 11.870013850 | 0.000014 |
| 198 | 14.584464914 | **14.584299439** | 14.571428571 | 0.000012 |
| 181 | 13.977012333 | **13.976907201** | 13.950819531 | 0.000008 |
| 267 | 16.858931082 | **16.858873172** | 16.838815270 | 0.000004 |
| 230 | 15.684455617 | **15.684411426** | 15.682926829 | 0.000003 |

## n>324 twisted 的 19 个改善（相对 round2b；无 target 比较）

596 (+0.000448), 867 (+0.000233), 813 (+0.000161), 696 (+0.000155), 700 (+0.000091),
699 (+0.000074), 927 (+0.000068), 930 (+0.000047), 754 (+0.000038), 461 (+0.000032),
925 (+0.000030), 932 (+0.000027), 648 (+0.000025), 928 (+0.000020), 929 (+0.000017),
598 (+0.000012), 811 (+0.000011), 810 (+0.000008), 753 (+0.000006)。
完整 L_old/L_new/path 见 `report.json`。

## 文件

- `report.json`：task / baseline / gap / 33 improvements（含 certified (ok,L,why)、npy path、params）/
  71 条 certification / 4 轮 lns_runs / totals
- `report_lns_r1.json`, `report_lns_r2.json`, `report_lns_r3.json`, `report_lns_twisted.json`：各轮明细
- `n*.npy`：71 个已认证候选（shape (n,3) float64）
- 代码：`../../small_targets.py`（新增 --baseline/--out/--tag 参数）、`../../small_report.py`（通用化）

## 复现（`competitions/squares-in-squares`，`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`）

```bash
PY=../../.venv/bin/python
BASE=research/frontier/round2b/merged_round2b.csv
OUT=research/frontier/candidates/small2
$PY -m research.frontier.small_targets lns --workers 8 --ns all --seeds 1,2 --budget 12 \
    --baseline $BASE --out $OUT --tag r1
$PY -m research.frontier.small_targets lns --workers 8 --ns all --seeds 3,4 --budget 12 \
    --baseline $BASE --out $OUT --tag r2
$PY -m research.frontier.small_targets lns --workers 8 --ns top30 --seeds 5,6 --budget 15 \
    --baseline $BASE --out $OUT --tag r3
$PY -m research.frontier.small_targets lns --workers 8 --ns <113 twisted n> --seeds 7 --budget 10 \
    --baseline $BASE --out $OUT --tag twisted
$PY -m research.frontier.small_report --out $OUT --baseline $BASE --task "task-6 ..."
```

## 备注 / 限制

- r1 是在 lead 通知 round2b 之前用 round2 做 baseline 跑的；候选已保存，最终报告统一按
  round2b 重新比较、剔除不再更优的 8 个 saved。
- 收益全部来自 LNS 扰动 + probe quench 的随机命中；r3 top30 的 7 个改善全部与 r1/r2 的 n 重叠
  （只有 n=206 的值更优），说明 top30 的更长预算收益有限。twisted n>324 的 19 个改善是全新的
  （task-5 未扫过这些 n）。
- 未做固定 target 边长的尝试（task-5 已证 0/10,274）；未改 core/squeeze/其它候选目录；未 git commit。
