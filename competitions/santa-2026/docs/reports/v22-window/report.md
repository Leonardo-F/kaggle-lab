# v22 roadmap ②：跨相邻目标的小窗口联合重写

状态：**dev 24 题与 holdout 100 题的同预算 A/B 均未出现改善（详见第 3/4 节）。**
不发生任何成绩指针变更。

- 输入：`experiments/merged-best-131535.csv`（SHA-256 `a220e2fd…e4e2`，1,000 题 131,535）。
  官方题面 `data/puzzles.csv` 同上；cohort 见 `research/v22-roadmap/cohorts.json`。
- 不涉及 shift-join、寄存器放松、CP-SAT 或种子扫描。单一 seed 20261228，预算固定。

## 1. 窗口与边界（最小原型）

- 对一个合法程序，取 `cone_graph.graph` 的值图与首次定义顺序；**窗口**是首次定义顺序
  上的连续切片（长度 8/6/4），且切片最后一个节点是一个目标。这样的窗口通常跨 2 个
  相邻目标（dev 中 1,896 个窗口有 1,359 个含 ≥2 个目标）。
- **窗口入口值** `B`：切片节点的操作数中不在切片里的值（旧值，原样保留）；
  **窗口出口值** `O`：切片里的目标，以及切片里被切片外节点读取的值。
- 冻结窗外：窗外所有值/定义不动（只有整体 `cone_graph.schedule` 的寄存器编号按既有
  调度器重排）。窗口内用一个小「mini 题」重建：starts=`sorted(B)`、targets=`sorted(O)`、
  同 `value_limit`、同 48 寄存器，原切片图经同一 `schedule` 得到一个合法的 mini 程序。
- **有界搜索**：对该 mini 题调用现有 4 个算子（V19 阶段链里的同一套 seed/参数）：
  `refine`（8×16，seed 84974）、`walk`（seed 334598）、`split`（seed 871730）、
  `cascade`（seed 41118）。任一返回更短 mini 程序 → 用
  `cone_graph.graph` 转成新定义嵌入原值图 → 对**整题**重新 `schedule` 并 `replay`；
  只接受整题严格更短且回放合法的解。
- 预算控制：按 `resource.getrusage(RUSAGE_CHILDREN)` + 本进程 CPU 计 3 CPU 秒/题；
  窗口按 `windows_for` 的固定顺序依次尝试（长度 8 → 6 → 4，末端按首次定义顺序），
  成功一次即重算窗口后继续，直到预算用尽。窗口集合与顺序与 dev 预扫描一致。

## 2. 同 CPU 预算的 A/B

- **A**：现有 v21.6 值集退火器，`--cpu --multi-temp --threads 1 --time 3
  --seed 20261228`，从 131,535 出发（与调度实验同一算子与种子）。
- **B**：上面的窗口重写，3 CPU 秒/题预算。
- 同一个 cohort（dev 24 → holdout 100），同样本、同预算；两侧输出都做
  `src/verify.py` + `research/joint-search/replay.cjs` 双回放。

## 3. dev 24 结果

3 CPU 秒/题、seed 20261228、同一起点 131,535（子集 3,327）：

| 臂 | 子集总分 | 相对基线省 | CPU 秒 | 备注 |
|---|---:|---:|---:|---|
| A（v21.6 3 s） | 3327 | 0 | 72.089 | 24 题无变化 |
| B（窗口重写 3 s） | 3327 | 0 | 74.561 | 190 个窗口、0 次接受 |

- 逐题 A−B 全为 0（24 平）；两臂 24/24 双回放通过（`A.*` / `B.*`）。
- 冻结 gate `Σ(A−B)≥4`、B 严格胜 ≥2、去最大胜题 ≥1：全部失败。机械上它在 24 题
  一题没改。

## 4. holdout 100 结果

| 臂 | 子集总分 | 相对基线省 | CPU 秒 | 备注 |
|---|---:|---:|---:|---|
| A（v21.6 3 s） | 11958 | 0 | 300.281 | 100 题无变化 |
| B（窗口重写 3 s） | 11958 | 0 | 314.896 | 865 个窗口、0 次接受 |

- 逐题 100/100 平；两臂 100/100 双回放通过。
- dev + holdout 124 题：B 共尝试 1,055 个窗口（约 3 秒预算内每題 8 个），0 次改善。
- **注意（运行噪声）**：③ 的 uniform 3 s 同样 seed/cohort 在 holdout 的
  `scored_0483` 上找到 166（−1）；我们这次 3 s 的 A 臂同一题日志是 167→167。
  v21 的 `--cpu` 到点截止使 3 s 的逐题收益有 0↔1 步的波动；因此「本次 A 也是 0」
  不是对 v21 3 s 的普遍断言，只是本次同预算对照的读数。

### 运行更正

第一次 window A/B 运行时，`window_ab.run_v21_arm` 误把 q 元组传给
`algorithms.common.replay(row, p)`，`except` 把异常吞掉，A 臂所有 v21 改进会被丢
（当时 holdout 的 `scored_0483` 就出现过 166）。已改用
`algorithms.cone_graph.replay(q, p)` 并原样重跑 dev/holdout；本报告只采用重跑后的
数字（两次 B 臂都是 0，因为预扫描已显示没有窗口命中）。`window_rewrite.try_window`
也有同一个签名错误（同样会拒绝一切候选），一并修复。

## 5. 设计前的 dev 预扫描（说明为什么这是弱机制）

- 对 dev 24 题，**全部**窗口（1,896 个）逐个用上面的 4 个算子尝试：7,584 次算子
  调用，**0 次改善**。每题的窗口数 0–96（`scored_0887` 没有满足条件的窗口）。
- 另外对 48 个「≥2 目标」的 dev 窗口用 v21.6 mini（0.2s/窗口）试写：0 次改善。
- 在设计的排除题（`scored_0001`、`scored_0003`）上，全部 180 个窗口 × 4 算子和
  30 个窗口 × v21 mini（0.5s）也都为 0。
- 因此 B 在 3 秒预算下能尝试约 1/3 的窗口；命中率在预扫描中为 0。这个负结果是预期
  内的，但 A/B 仍按冻结协议跑完。

## 6. 说明与限制

- 现有 `schedule` 无溢出；它不重算。所以「更短 mini 程序」= 更少的不同节点数。
  没有把「重新算一次」作为允许的替代（那会把窗内外的边界变复杂）。
- 窗口内重建只看 `B`（窗口入口操作数），没有利用更早的全部值；这是有意的最小原型。
- 没有修改 `src/`、默认版本、`submissions/latest.json`；未提交 Kaggle。

## 复现

```sh
cd competitions/santa-2026
python3 research/v22-roadmap/window_scan.py   # dev 全窗口预扫描（已跑，0 命中）
python3 research/v22-roadmap/window_ab.py dev \
  --outdir experiments/v22-roadmap/window/dev --jobs 8
python3 research/v22-roadmap/window_ab.py holdout \
  --outdir experiments/v22-roadmap/window/holdout --jobs 8
```
