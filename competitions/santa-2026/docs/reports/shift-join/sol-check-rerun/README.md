# shift-join 百题复核：修复预算控制后重跑，门槛未通过

2026-12-22，`research/santa-roadmap`，基线 `b1f4368`。这次不再走 Linux 云端原路径，
而是在本机 macOS arm64 上用 [`budget_control_mac.py`](../../../../research/shift-join/budget_control_mac.py)
把修好的 CPU 预算控制跑完；冻结的 100 个 ID、60/64 CPU 秒预算、seed 20261225 和原
`sol-check.json` 的通过门槛都没有改。

**结论：100 对全部完成，但门槛失败。净省 A−B=0（5 胜 5 负 90 平），纯改写 0 胜、
A−纯改写=−7；不扩样，不继续 shift-join，不改成绩指针。**

## 输入等价性与与上一轮的区别

- 官方题面 SHA-256：`b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`。
- 唯一可用的原冻结输入是私有 131,589 文件；本机没有它。使用
  `submissions/joint-best-per-puzzle-score-131590.csv`（SHA-256 `1c1a7f3b…ad4c5`）作为基线。
  131,590 与冻结所用的 131,589 只在 `scored_0823` 差 1 步，而该 ID 在冻结后缀排除表中；
  100 个 `program_sha256`、`target_cut_sha256`、`puzzle_row_sha256`、`subset_input_sha256`
  与 `subset_puzzles_sha256` 都与原 freeze 完全一致。重算 `sol_check.selected(rows, base)`
  的结果和原 freeze 条目逐字段相等，见 `started.json` 的 `baseline_note` 和
  `frozen_subset_input_sha256`。
- 与原先中止的云端百题不是同一工具链：macOS 27.2.1 arm64、Apple clang 21、Python 3.13.2、
  Node v20.17.0。新增时不声称这是对原中止运行的逐题复现；这是修复预算后的新完整证据。
- 本机没有 `clock_getcpuclockid`，`budget_control_mac.py` 以 `proc_pid_rusage` +
  `mach_timebase_info` 读 live child CPU 时钟（同时设置 DYLD_LIBRARY_PATH）；ITIMER_PROF、
  RLIMIT_CPU、目标/硬限、最小余量、原子 checkpoint 和验收规则与 budget_control.py 相同。
  CPU 时间按父进程 CPU + 每个已结束子进程 user+sys 计，含 join、调度和回放开销。
  本机做不到 CPU 亲和性绑定；未声称与云端时序轨迹相同。

## 结果

100 对、4×100 程序双回放都通过；总 CPU 与逐题上限都合规。

| 指标 | 值 | 冻结门槛 |
| --- | ---: | ---: |
| H（100 题） | 22,162 | — |
| A（原 v21.6） | 22,155 | — |
| pure（只做改写） | 22,162 | — |
| B（改写后余时 v21） | 22,155 | — |
| Σ(A−B) | **0** | ≥8 ❌ |
| Σ(A−pure)（带符号） | **−7** | ≥5 ❌ |
| pure 严格短于 A 的题数 | **0** | ≥6 ❌ |
| 去掉最大配对胜题后 Σ(A−B) | **−1** | ≥4 ❌ |
| B / A 总 CPU | 0.999989 | ≤1.02 ✅ |
| 单臂最大 CPU | 59.7728 / 59.7679 | ≤60 目标、≤64 硬限 ✅ |
| Python+BigInt 双回放 | 400/400 | 全部 ✅ |

配对结果为 5 胜 / 90 平 / 5 负；A 与 B 相对 H 都省 7 步，B 的 7 步全部发生在 v21 剩余时间
（`B_v21_saved=7`），纯改写在 100 题的带符号净收益是 −7。没有题目靠 shift-join 严格缩短。
门槛失败即按原协议停止：不扩到全部 6/7 步层，不扫种子，不调参，不合并成绩指针。

## 产物与复现

- 汇总：[summary.json](summary.json)、[paired.json](paired.json)、[replay.json](replay.json)
  （四份 100 题批量回执 + 100×4 单题回执）、[ledger.json](ledger.json)（逐题 CPU、join、
  v21 日志与哈希）、[started.json](started.json)（工具链和冻结指纹）。
- 运行器：[`research/shift-join/sol_check_budget.py`](../../../../research/shift-join/sol_check_budget.py)；
  修复版预算适配：[`budget_control_mac.py`](../../../../research/shift-join/budget_control_mac.py)。
- 复现实验（从赛题目录；只接受新输出目录）：

```sh
python research/shift-join/sol_check_budget.py run \
  data/puzzles.csv submissions/joint-best-per-puzzle-score-131590.csv \
  experiments/shift-join/sol-check-131590-rerun --jobs 4 --memory-gb 5.0
python research/shift-join/sol_check_budget.py verify \
  data/puzzles.csv submissions/joint-best-per-puzzle-score-131590.csv \
  experiments/shift-join/sol-check-131590-rerun
```

- 改动前后还保留了 24 道寄存器压力 A/B 的独立结果；
  该结果同样门槛失败，见
  [v21-regpressure 报告](../../v21-regpressure/report.md)。
- 只读取本轮新候选的合法更短程序做逐题取短可得 **131,539**（见
  [merged.python.json](merged.python.json) /
  [merged.bigint.json](merged.bigint.json)），但它混合了多个门槛失败实验的合法单题收益，
  不用于宣称 shift-join 或 v21 寄存器机制通过。
