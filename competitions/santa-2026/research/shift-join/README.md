# 单目标改写实验

[实测报告和交接](../../docs/reports/shift-join/report.md) · [冻结题单和预算](protocol.json) · [原 v21 来源](../v21/NOTICE.md)

本目录只处理混合程序的局部改写。所有命令从 `competitions/santa-2026/` 执行。官方题面、Sol 原文件及编译产物均保留在本地。以下命令使用 Linux、Python 3.12、Node.js 和 g++，工具链实测版本及指纹见 [metadata.json](../../docs/reports/shift-join/metadata.json)。

## 不用搜索的复核

只需原始官方题面。这条命令核对封存的 8 份输入程序、所有局部算式、整题程序、回执和计分。八题均在原 Sol 单行更新之外，因而还能对照仓库旧归档逐行核对。此命令不会复现 Sol 全文件的字节哈希。

```sh
python3 research/shift-join/replay.py data/puzzles.csv
```

若有 Sol 原文件，下面的命令还复核 131,589 全文件的哈希、千题双回放和选题。

```sh
python3 research/shift-join/probe.py data/puzzles.csv experiments/santa-hybrid-131589.csv \
  docs/reports/shift-join --verify
```

## 重新运行冻结的八题实验

```sh
set -eu
python3 research/v21/build.py
export LD_LIBRARY_PATH="$PWD/experiments/v21-tools${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
experiments/v21-tools/v21_triwalk_pro --self-test
mkdir -p experiments/shift-join
g++ -std=c++17 -O3 -Wall -Wextra research/shift-join/join.cpp -o experiments/shift-join/join
python3 research/shift-join/test_join.py -v
python3 -u research/shift-join/probe.py data/puzzles.csv experiments/santa-hybrid-131589.csv \
  experiments/shift-join/dev
```

输出目录及其同级的 `dev-logs` 必须是新目录。程序先按 SHA-256 核对两个输入，再做千题双回放和依赖统计。只有固定八题进入搜索。四个进程分别串行执行单题两臂，v21 单线程、单题一进程，固定种子 20261225，不带 variants。外层用 Python 进程及其子进程 CPU 总和计费，启动、调度和臂内合法性检查计入，统一的赛后双回放单列。搜到截止点附近的算式及 v21 路径可能随机器负载变化。复核实际结论请使用已封存的程序。

## 实现边界

- `probe.select` 仅考虑未被后续指令引用的原目标。断开其配方，按使用次数递减删除不再需要的非目标祖先。初值、其他原目标和仍被使用的值保留。每题只试独占指令最多的一个出口，并列取值较小者。
- `join.cpp` 以保留下来的值和初值为 K，预计算用一条、两条指令可新得到的值集合 S1、S2。两步表只存值，命中后逆推配方。对目标 T 和正整数 d、r，要求正的 T+r 或 |T−r| 不超过题面上限且能被 d 整除，再按剩余步数合成商 q。最后两步是 d×q 和有方向的加减。移位量 r 可以大于 d，也可以大于 T。
- 从 K、S1、S2 分摊 d 和 r 的成本。d 在 S1 且 r 为 S1 与 K 的和或差时，按模 d 的余数匹配，再做整数复验。商的两步及以下查表，三至五步用有限拆分。按固定的乘数区间交错处理，原生搜索限 55 CPU 秒或 12 个不同三元组。范围、顺序、商的语法和时限都限制覆盖面。失败不证明最优。
- Python 逐条重算见证，只允许使用 K 和本次已生成的操作数，接回原图后重新分配寄存器。先用仓库 `cone_graph.schedule`，失败时调用原 v21 的 `regc_compile_dag` 第三阶段，禁用重算。保留配方相同的检查在封存时独立进行。首个合法严格缩短解之后只尝试更短候选，距预算上限不足三秒跳过调度。失败沿用输入。剩余预算才交给原 v21。
- 证据中的 `probes` 是循环工作量计数，部分按整批预记。`divisible` 包含重复命中，`hits` 只去重 (d,q,r)，三者都不计作实际节省。只有重新排程并通过两套解释器的指令数才计分。

## 重建四条改写和完整候选

`orders.json` 给出每个成功图的拓扑顺序。先按输入程序的首次写入顺序保留未删除节点，再接上新配方中的新值。顺序文件是这个列表的零基排列。按最后一次使用释放操作数，简单调度器取最小空槽，regc 使用后进先出。这样从算式和顺序即可逐字节恢复四条程序，无需重新运行限时调度器。复核入口也检查这一点。

```sh
python3 research/shift-join/restore.py data/puzzles.csv experiments/santa-hybrid-131589.csv \
  experiments/santa-hybrid-131585.csv > experiments/shift-join-candidate.json
cmp experiments/shift-join-candidate.json docs/reports/shift-join/candidate.json
```

此步骤不运行搜索，输出路径必须未被使用。只读取 Sol 输入、[逐题算式](../../docs/reports/shift-join/ledger.json)和[节点顺序](../../docs/reports/shift-join/orders.json)，核对程序哈希并对完整候选双回放。完整文件不进入 Git。后续 Sol 对照仍从 131,589 开始。
