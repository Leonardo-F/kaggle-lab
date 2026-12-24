# 百题复核预算控制诊断与修复（仅诊断，不计分）

## 范围与输入

从 `0fec123c27c735ea44d95ddf56881486d6e3d700` 接续。沿用 [原中止报告](../sol-check/README.md)、[原失败回执](../sol-check/failure.json)、[冻结题单](../sol-check/freeze.json)，不重跑百题。官方题面及 131,589 输入的 SHA-256 分别为 `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428` 和 `3f91ff016476ebcc02f3d59f40c070f87ec2c27c496c81150eed3f9b8f4831e6`；本轮千题输入 [Python/BigInt 回放](baseline_replay.json) 再次通过。冻结文件 SHA-256 `51e39d524e3abe0f101e55896522452c847d3c0336d58afeecfc824c1a56ce8c` 未变，原 58 对及 5 个单臂结果保留原样。

固定诊断题为 `scored_0581`（历史超限）、`scored_0771`（历史 A=63.868685 CPU s，已完成题中最接近硬限）、`scored_0728`（冻结首题，正常对照）。不换题、不扫种子、不测其他正式题。所有诊断独立于原实验。工具链 GCC 14.2.0、Python 3.12.16、Node v24.24.0、Linux 与原百题一致。旧 V21 二进制/原动态库/原 join 执行文件的哈希与原百题完全吻合；新二进制只供本研究限时入口使用。输入、冻结文件、旧程序及新源码/二进制指纹见 [summary.json](summary.json)。

## 1. 原因核查（先运行原程序，再加计时埋点）

原 `trial()` 以 `process_time + RUSAGE_CHILDREN.ru_utime + ru_stime` 的增量计费，涵盖父进程和已回收的子进程全部用户/系统 CPU。V21 的 `--cpu` 使用 `CLOCK_PROCESS_CPUTIME_ID`，但正常的 `runCore` 计时从进入核心开始，并非从进程启动开始；解析、初始化、最终输出等还需时间。原 `RLIMIT_CPU` 只限制单个子进程、取硬余量的 ceil 整秒，不能保证整臂 64 秒。原 `runCore` 每 64 次迭代检查局部时限，在 rebuildMove 前后另检查一次；不能在单次长调用中强制停止。寄存器编译器没有接收外层绝对 CPU 截止点。

先用原二进制及原 `trial` 仅执行三个 A 臂，各一次，并在失败之后保留其诊断输出（不视为合格运行）。具体命令、所请求 59.998–60.000 CPU s、父/子用户/系统 CPU、返回/退出原因、实际程序与 CSV SHA-256 及双回放详见 [original/](original/)。

| ID | 原 A 本轮实测 CPU (秒) | 父 CPU | 子 CPU | 退出 |
|---|---:|---:|---:|---|
| scored_0581 | 60.038355 | 0.017020 | 60.021335 | 正常 |
| scored_0771 | 64.581531 | 0.012749 | 64.568782 | CPU cap exceeded |
| scored_0728 | 60.047303 | 0.014766 | 60.032537 | 正常 |

因此，**本轮重新出现同类硬限违规，但不是在原失败题上**。0771 超限主要是子进程 CPU，不能归因于 Python 父进程开销。原 0581 失败发生时未记录确切 CPU/调用栈，本次原二进制与埋点二进制均未复现该题的超限；不能声称精确解释了那一次历史失败。

用 [budget_trace.py](../../../../research/shift-join/budget_trace.py) 从冻结 V21 生成只增加时间记录、不改搜索策略的埋点版，在 0581、0771 各运行一个 A 臂，实际 CPU 分别为 60.041927、62.281502 秒。原 [0771 trace](trace/scored_0771.stderr) 记录以下调用（秒，V21 进程 CPU 时钟）：

| 调用 | 开始 | 结束 | 耗时 | 原截止点 |
|---|---:|---:|---:|---:|
| rebuildMove | 54.476861 | 62.252615 | 7.775754 | 60.008265 |
| onState → schedule | 54.480860 | 62.252615 | 7.771755 | 60.008265 |
| compileCurrentScWithRegc 第一次 | 54.480860 | 60.581721 | 6.100861 | 60.008265 |
| compileCurrentScWithRegc 第二次 | 60.581721 | 62.192617 | 1.610897 | 60.008265 |

外层直到 62.252615 才执行 after_rebuild_stop 检查。已证实一个**实际越过截止点的长调用机制**：原调度时限未被传入原生寄存器编译器，甚至在第一次编译已经越界后仍开始下一次编译，最终由外层检查退出。埋点增加计时成本，限时随机搜索轨迹可能变化，故这不是旧 0771 的逐操作复现。原 0771 未埋点日志内部约 64.6 秒，而父进程的额外 CPU 很小。详见 [trace/](trace/)。

## 2. 修复过程、边界与失败证据

第一版尝试添加独立 `ITIMER_PROF`、整秒 RLIMIT 硬后备与 V21 严格更短合法 incumbent 的原子检查点。两题完整返回但 0771 A 仍失败：V21 内部报告约 72.3 秒，外层实际硬限检查抛错；该版异常路径未保存精确父子 CPU，不能把 72.3 当作整个臂的精确耗时。这说明本云环境中不能**仅**依赖这两个内核限制；没有证据进一步归因到具体内核/虚拟化实现。保留 [第一版日志、回执及源码快照](attempt1/)，未将失败结果计入任何实验。

第二版（本次交付）只增加预算控制，**旧 probe.py、join.cpp、V21 原始源码、原寄存器编译器源码及冻结入口均未改动**。使用 [budget_build.py](../../../../research/shift-join/budget_build.py) 从已校验的原始源码应用 [V21 限时补丁](../../../../research/shift-join/v21-budget.patch) 和 [regc 限时补丁](../../../../research/shift-join/regc-budget.patch)，单独构建并链接专用 V21/libreg_compiler；不覆盖原工具。算法的算术生成、图、排程搜索/参数、迭代限制、随机选择、种子、接受规则均保持不变；仅截止时停止或跳过未完成操作。

- 统一 [budget_control.py](../../../../research/shift-join/budget_control.py) 的 arm CPU 账本计入父进程、每个已结束的子进程 user+sys，连调用/监控/调度/臂内回放开销一并计算。原目标 60、硬限 64；原生 B 最多 55 不提高。固定预留 0.25 秒收尾，0.05 秒协作退出，原生 0.10 秒保护余量。这些是预算安全余量，不是通过收益选出的搜索参数。
- 在内核 profiling timer 及整数 RLIMIT 后备之外，Linux 监督器以 10ms **墙钟轮询间隔**读取子进程的实时 **进程 CPU 时钟**（glibc `clock_getcpuclockid`），加上该次调用期间父 CPU，到期发送 SIGPROF。墙钟轮询间隔并不是计分时间。异常非预算退出或真实超限仍 fail closed，不当成正常返回。每个子进程的 CPU、信号、实时读数及退出状态在检查之前保存。
- V21 传绝对 CPU 截止点给 regc 的 C ABI，后者在长搜索循环增加 145 处固定步幅的检查入口，每 256 次轮询检查 CPU，并在主要阶段入口直接检查。截止使用专用异常回到 C ABI，返回 -125，V21 只捕获该截止异常并输出当前最佳；不将未完成编译视为合法解。V21 在长操作入口和 beam 边界也检查，不等待外层 64 次迭代。新增的预算检查本身会占用 CPU。
- 原生 join 仍用原二进制和原搜索，只增加 CPU 截止保护；强制截停时仅消费已 flush 的完整算式行，不臆造缺失的原生统计；逐条按照原 `apply_steps` 验算。原 `allocate()` 单独放入受控子进程，使用带截止检查、同算法的 regc；完成且严格更短、重放合法才替换纯改写 incumbent。未完成配方/排程不算收益。B 余量传给同一限时 V21。
- V21 在每次物理 incumbent 更新后再次精确验证，写临时文件并原子 rename；预算信号中断长调用时返回最近已原子提交、验证过的最佳解（或验证过的传入程序），不会读取半写文件。极小的“刚验证但尚未原子提交”窗口可能使在途候选未保存；不声称取得截止时尚未提交的解。正常完成的输出也验证且不得丢失更短的已提交 incumbent。

这套控制在本次实测中有效，但不是对所有可能机器负载及 CPU 时钟更新粒度的形式化实时保证；仍保留最终硬上限拒绝检查。专用入口当前只接受这三个诊断 ID，不直接替换原正式百题脚本。

## 3. 修复后同预算小样本，仅技术验收

三个固定题各运行一对 A/B，沿用冻结 AB 顺序（本三题均 AB）、原种子 20261225、--multi-temp、单线程，无 variants。以下耗时为实测整个 arm CPU，非墙钟。所有输出比较原输入严格非增；诊断不计算正式收益门槛。

| ID | A CPU (秒) | A 退出 | B CPU (秒) | B 退出 | H/A/pure/B |
|---|---:|---|---:|---|---|
| scored_0581 | 59.760137 | cpu_guard | 59.729187 | cooperative_deadline | 253/253/253/253 |
| scored_0771 | 59.765946 | cpu_guard | 59.737533 | cooperative_deadline | 269/269/269/269 |
| scored_0728 | 59.763876 | cpu_guard | 59.733129 | cooperative_deadline | 263/263/263/263 |

六臂均低于 60 CPU 秒，未触发 64 硬限。三个 A 均由实时 CPU 监督器发送 SIGPROF，随后使用合法原子 incumbent。原生 B 实测子 CPU 分别约 54.628、54.572、54.523 秒，均低于 55；全臂还包括监控与准备、调度及剩余 v21。0581 原生有一个完整算式行，独立排程耗时 1.756 CPU 秒，未通过严格缩短接受条件；最终未生成新短解。三题 B 的 V21 正常执行协作退出分支。每题四份程序各通过独立 Python 与 BigInt（12/12），两个正常题的新旧各四项程序哈希逐字节相同。详细 CPU 分账、实时监控、退出理由、完整算式、各程序长度与哈希以及两种回放见 [final/](final/) 与 [summary.json](summary.json)。

原 V21 9/9 自测通过；针对修复的 [5/5 合成单元测试](fixed2-tests-final.log) 通过，包括子进程主动取消 ITIMER_PROF 时仍被实时监督器截停、regc 的 C ABI 协作截止、真正 V21 严格更短检查点的双回放、半写文件隔离及非预算异常拒绝。这些是非竞赛的技术测试，不是替代正式数据。

## 4. 对原 58 对的影响及下一步

原文件、冻结题单、已完成 58 对的程序、哈希和原回执都保留不修改。58 对在原旧执行路径下仍可作为历史 A/B 证据，每对均通过原合法性检查且未超过原硬上限；但它们并不是修复后的执行结果。旧 A/B 可能因长操作超出目标 60 秒而获得额外搜索时间，修复又增加了真实监控开销、改变截停位置、可能略少 CPU 搜索，时间相关随机轨迹及输出不保证一致。两道正常题虽本轮哈希恰好一致，却不能证明全部 58 对等价；**不可拼接新旧结果**。如用户另行决定复核，应冻结新预算实现/二进制/回放口径及同一 100 ID，完整一轮重跑后才应用原带符号收益门槛；这次不自动跑。未更新成绩、默认版本、main 或 Kaggle。

## 复现（仅三题诊断）

从赛题目录，原官方题面和原 131,589 私有文件路径自行填入，输出目录必须新建。先确保原 v21-tools 原始二进制/库及 join 指纹匹配原百题冻结清单。

```sh
python research/shift-join/budget_trace.py experiments/shift-join/budget-trace-rebuild
python research/shift-join/budget_diagnose.py data/puzzles.csv experiments/santa-hybrid-131589.csv experiments/shift-join/diagnose-original-0771 scored_0771
python research/shift-join/budget_diagnose.py data/puzzles.csv experiments/santa-hybrid-131589.csv experiments/shift-join/diagnose-trace-0771 scored_0771 --binary experiments/shift-join/budget-trace-rebuild/v21_trace

python research/shift-join/budget_build.py experiments/shift-join/budget-fixed-rebuild
python research/shift-join/test_budget_control.py --binary experiments/shift-join/budget-fixed-rebuild/v21_budget -v
python research/shift-join/budget_control.py data/puzzles.csv experiments/santa-hybrid-131589.csv experiments/shift-join/diagnose-fixed-0771 experiments/shift-join/budget-fixed-rebuild/v21_budget scored_0771
```

其余两道诊断 ID 参照命令，非正式重跑。原始历史回执与本轮新诊断严格分开；限时轨迹不承诺逐次本机相同。
