# v53 时间缩放探针：10 s → 60 s → 240 s 的收益不达门槛；副产物 131,151

2026-12-27，`research/santa-roadmap`，输入 v49 的 **131,155** 候选
（`submissions/joint-best-per-puzzle-score-131155.csv`，SHA `9cdd97c6…cd53`）。
未改 main / `submissions/latest.json` / 默认版本，未推送。

## 1. 前置测量：重调度不可能省步（L − N = 0）

对 1,000 题逐题计算程序长度 L 与目标闭包所需的值 DAG 节点数 N
（`measure_overhead.py`，结果 `overhead.json`）：**L = N = 131,155，1,000/1,000 题差值为 0**。
每个程序恰好把每个所需值计算一次，没有重算、没有寄存器溢出代价。
因此任何只改求值顺序 / 寄存器分配的「纯重调度」都不可能缩短程序；
所有收益只能来自更小的值集合闭包。这解释了 v22-window、Rudolph polish 等局部算子在
当前候选上为何是 0 收益，也说明公开前沿「峰值寄存器更低」并不对应我们的长度开销。

## 2. 探针设计（预注册，`freeze.json`）

- 问题：v21.6 一直只跑 10 s/题；时间拉长是否能换来更多严格缩短？
- dev：按 (−L, id) 排序，L>200 的 164 题按步长取 12 题，150<L≤200 的 209 题取 12 题，
  共 24 题（L 157–290，合计 5,000）。
- 四臂（`--cpu --multi-temp --threads 1`，同一 v48 variants 池）：
  A10（10 s，seed 20261260）、A60（60 s，同 seed）、A240a（240 s，同 seed）、
  A240b（240 s，seed 20261261）；A240best = 逐题取 a/b 较短者。
- 门槛 G1：saved(A240best) ≥ 2×saved(A10) **且** saved(A240best) ≥ 6。
  只有通过才对长题做长时间定向 pass。
- 只计回放合法（`cone_graph.replay`）且严格更短的程序。

## 3. 结果：G1 未通过

| 臂 | 省步 | 每题 |
| --- | ---: | ---: |
| A10 | 0 | 0.000 |
| A60 | 0 | 0.000 |
| A240a | 1 | 0.042 |
| A240b | 4 | 0.167 |
| A240best | **4** | 0.167 |

- 96 个作业全部正常结束（`job_failures=[]`），wall 2,221 s，约 13,200 CPU s。
- 省步落在 3 题（`improved.csv`）：`scored_0530` 157→155（两个 240 s seed 都缩短）、
  `scored_0698` 216→215、`scored_0742` 179→178；长题分层（L>200）只省 1，中层省 3。
- 收益确实随时间上升（0 → 0 → 1/4），但 **240 s×2 seed（480 CPU s/题）只换来 0.167 步/题**。
  按此外推：L>200 的 164 题需约 78,700 CPU s（10 并发约 2.2 h）预期只省约 27 步；
  全千题需约 133 CPU 小时，预期约 170 步且置信度低。不足以作为通向 <131,000 的主路线，
  按预注册停止，不做扩样、不加时间。

## 4. 副产物：合法单题结果并入研究候选 131,151

按 v27 先例，把 3 条回放合法的严格更短程序逐题并入 131,155：

- `experiments/v53-time-scaling/out.csv`（`experiments/` 被 git 忽略，仅本地）：
  **131,151**，最长 290，SHA-256 `fd1540ae66db25e4e20f2cfe5285e7fa63bc7e34d1f450b5a7bc187b56730871`。
- `src/verify.py` 1,000/1,000（`python.json`）与 BigInt 回放 1,000/1,000（`bigint.json`）一致。
- 这是研究候选，不是门槛通过的结果；`submissions/latest.json` 仍指 131,590 正式归档。
- 当前研究候选 **131,151**，距 131,000 还有 151 步（严格低于需再省 152 步）。

## 5. 判断

- 10 s 级 v21 已饱和（A10 = A60 = 0）；长时间退火有收益但每 CPU 秒的产出比 10 s 轮更低
  （0.167/480 ≈ 3.5e-4 步/CPU s，而早期 10 s 轮约 1e-3 步/CPU s）。
- 结合第 1 节，局部改写、调度、加时间三条路都已在当前候选上封顶；
  剩余缺口需要**新的构造方式**（整题级多目标共享主干、结构不同的交叉父本），
  而不是继续在现有值集合附近搜索。

## 复现

```sh
cd competitions/santa-2026
PY=/opt/miniconda3/bin/python3
$PY research/v53-time-scaling/measure_overhead.py submissions/joint-best-per-puzzle-score-131155.csv
$PY research/v53-time-scaling/probe.py --freeze && $PY research/v53-time-scaling/probe.py --run
$PY src/verify.py data/puzzles.csv experiments/v53-time-scaling/out.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v53-time-scaling/out.csv
```
