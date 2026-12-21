# Sol 百题复核：冻结协议、复现入口与回放

> **2026-12-22 后续：** 已用修复的 CPU 预算控制在 macOS 完整重跑同一 100 题冻结集，**门槛未通过**（Σ(A−B)=0，纯改写 0 胜）。结果与工具链差异见 [sol-check-rerun](../sol-check-rerun/README.md)。本文保留的是原云端中止记录。

本轮从 `327925a11ea1a26440273f31adfd3667a8bb70e1` 继续，仅验证既有移位乘积改写（shift-join）。协议为 [sol-check.json](../../../../research/shift-join/sol-check.json)。没有修改 `probe.pair`、原生搜索、调度器、优化器、默认配置或历史成绩归档。

## 开跑前

- 官方题面 SHA-256: `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`。
- 唯一研究基线 SHA-256: `3f91ff016476ebcc02f3d59f40c070f87ec2c27c496c81150eed3f9b8f4831e6`，131,589 步。用上一轮已封存的 mixed-bridge 开发集输出、原 131,590 输入与原合并脚本逐字节恢复，再做完整千题 Python/BigInt 回放。未读取 131,585 作为输入。
- [freeze.json](freeze.json) 在搜索开始前记录 100 题的确定性排序、题面/程序/目标剪枝哈希、运行顺序、协议和工具链。清除协议所列 suffix 与全部 cost8 后，四层可选数分别 38/44/54/53，抽取 35/35/15/15。交错，AB/BA 各 50 题，无替补。子集原始步数 22,162。
- [baseline_replay.json](baseline_replay.json) 千题双回放结果。冻结提交：`1230e1cd57c97dc16014b4f77128dd1308e7194c`。
- 原实验源文件、GCC 14.2.0、Python 3.12.16、Node v24.24.0 均一致；join 和 libreg_compiler.so 的二进制哈希也一致。V21 可执行文件为本云端按仓库 build.py 重编，SHA-256 `f566376353095908c2c1ff4cbe4f0de861d72a059c7276636fd40f3e35043fe5`，不同于原开发轮 `6becd3e121d14dc84b49aa8aed5b763c4057f8763355f56866614f04b6666287`；不能声称开发轮二进制逐字节相同。两臂均使用同一云端二进制，原源码未改，不按输出调整配置。
- 原 5 项 join 单元测试及 V21 9 项 self-test 均通过；另用合成台账检查 6 个 +1 和 7 个 −1 时净纯改写为 −1，拒绝通过。该测试不涉及正式题面搜索。

## 用原输入、原预算运行一次

以下命令从赛题目录执行（需私有官方原始题面与 131,589 原文件，路径按实际位置修改）。构建即使用原入口，运行入口拒绝复用已开始的实验目录。先将本地生成的冻结文件与仓库封存文件核对，再开始搜索；跨环境的工具链和二进制指纹可能有差异，必须明确记录，不应混用回执。

```sh
set -eu
python3 research/v21/build.py
export LD_LIBRARY_PATH="$PWD/experiments/v21-tools${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
experiments/v21-tools/v21_triwalk_pro --self-test
mkdir -p experiments/shift-join
g++ -std=c++17 -O3 -Wall -Wextra research/shift-join/join.cpp -o experiments/shift-join/join
python3 research/shift-join/test_join.py -v
python3 research/shift-join/sol_check.py freeze data/puzzles.csv experiments/santa-hybrid-131589.csv experiments/shift-join/sol-check
cmp experiments/shift-join/sol-check/freeze.json docs/reports/shift-join/sol-check/freeze.json
python3 -u research/shift-join/sol_check.py run data/puzzles.csv experiments/santa-hybrid-131589.csv experiments/shift-join/sol-check --jobs 8
```

复用 `pair()` 单线程种子 20261225，每臂目标 60 CPU 秒、硬限 64 秒；B 原生部分最多 55 CPU 秒，剩余给原 v21。单题两臂串行，同样输入，不跨臂融合。8 个 worker 为并发上限，固定核心亲和，并按保守表内存预算限制同时运行的题数；冻结题单、顺序、线程数与单臂预算不变。计入臂内启动、调度、回放 CPU，统一独立回放不计入 A 或 B 预算。

`sol_replay.py` 分别核对 4×100 合法程序与文件哈希、逐题两解释器回执、原图剪枝/算式见证/新图配方，并使用实际程序长度计分。验收的纯改写是 **带符号 Σ(A−pure)**（负值计入），不是 `extra_pure`。不能对未完成的百题做正式结论。完整结果可使用原环境同一冻结指纹，在无搜索模式下验证：

```sh
python3 research/shift-join/sol_check.py verify data/puzzles.csv experiments/santa-hybrid-131589.csv experiments/shift-join/sol-check
```

到达任一冻结停止条件即结束；不调参、不替补、不重试、不自动扩展千题，不刷新基线。

## 实际结果：停止（CPU 硬上限违规）

2026-12-21 19:58:37 (UTC+8) 开始，20:17:52 写入中止回执。原协议规定任一臂 CPU 违规立即停止，故本次没有完成百题复核，不得声称通过或不通过收益门槛。

| 状态 | 数量 |
|---|---:|
| 完成两臂 | 58 题 |
| 中断（已完成第一臂） | 5 题 |
| CPU 违规 | 1 题 |
| 未启动 | 36 题 |
| 已完成且臂内检查通过 | 121 臂 |

首次失败为冻结顺序第 63 题 `scored_0581`（independent/cost7，原长度 253，AB 顺序）。**A 臂**在既有 `probe.trial` 的 `require(end-start <= F["hard_cpu_s"], "CPU cap exceeded")` 检查中抛出异常。它是原 V21 对照臂，不是 B 的原生搜索。原函数在抛错前未保存实际耗时或输出，所以无法得知精确超出秒数、也不能归因到具体 V21 内部阶段。该检查计入父进程和子进程 CPU，子进程自身的 CPU limit 不代表整个 arm 一定在硬限内。已完成的 121 臂实际 CPU 区间 60.015739–63.868685 秒。协调器停止派发并终止其余 5 个活动 pair。未调整硬限、未重跑失败题、未续跑其余题。

- [started.json](started.json)、[failure.json](failure.json)、[run.log](run.log)：起跑和停止的原始证据。
- [status.json](status.json)：100 个冻结 ID 的逐题状态，已返回的程序长度、CPU、哈希与逐题**带符号**差值。
- [arm_ledgers.json](arm_ledgers.json)：已完成臂的原始日志与算式见证。
- [summary.json](summary.json) / [replay.json](replay.json) / [partial-replay.log](partial-replay.log)：**中止后取证回放**（不搜索）。58 个完整 pair 的 232 个程序，加上 5 个单臂题的 13 个程序，总计 245 个，分别为 input 63、A 60、pure 61、B 61。每个程序 Python 与 BigInt 完全一致，独立检查文件/程序哈希及实际长度、纯改写配方、CPU 和已封存的 pair 台账。完整 100×4 双回放未发生，不能以部分回执冒充完整通过。

正式计分条件未满足，故严格依协议**没有计算** Σ(A−B)、Σ(A−pure)、胜题数量、剔除最大胜题或聚合 CPU 比等百题门槛，也不基于部分结果作收益外推。由于 CPU 违反硬上限，实验不能通过，无后续机制搜索。未产生新完整混合 CSV；没有变更任何成绩指针。

### 中止证据归档

私有归档 `santa-shift-join-sol-check-aborted-evidence.zip`（721,488 bytes，SHA-256 `4f2e07d878803a778a802097efdd386f51e1a3b4d4818059594bb89169fe9c14`）包含已完成臂实际程序、逐题 pair 文件、失败记录、冻结清单、取证回放程序 CSV 和回执；不含官方题面。保留在私有 Library，不向 Git 提交临时程序 CSV 或官方题面。

如需要从原始封存程序再次独立复查（没有搜索或重试），用原官方题面和原 131,589 CSV，在新的临时目录先执行 `sol_check.py freeze` 重建并核对 `freeze.json`，再把证据 ZIP 解压至该目录（排除 `partial/`，保留其预期回执用于比较）。核对 `input.csv`、冻结文件、输入哈希之后执行：

```sh
python3 research/shift-join/sol_partial.py data/puzzles.csv experiments/santa-hybrid-131589.csv experiments/shift-join/sol-check-audit
```

取证入口拒绝完整实验，要求存在原停止回执；检查所有已有的程序和原图/见证、按标签做独立批量及单行双回放。它不调用 `pair()`、搜索器或优化器，不产生正式百题收益结论。
