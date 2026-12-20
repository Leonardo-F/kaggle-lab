# V18 等长分解对照：复现入口

唯一实验协议：[Astra 定稿](../../docs/roadmap/next-research-plan.md)（898995a）。只研究 R，不启动 S/F/H。
现有生产入口及其职责不变：

- [raw_v18.py](../../src/algorithms/raw_v18.py)：冻结的分层、seed、原生配置、Bloom 与 raw/hub1/hub12 候选顺序。
- [beam.hpp](../../src/algorithms/native/beam.hpp)：InverseBeam 的完整方案评分与 Builder；[refine.hpp](../../src/algorithms/native/refine.hpp)：Refine 和 Orchard（refine/bands 使用）。
- [arrange.hpp](../../src/algorithms/native/arrange.hpp)：原生 rescue；[cone_graph.py](../../src/algorithms/cone_graph.py)：Python 寄存器排程。
- [P1 研究记录](../v18-p1/)：历史构造证据，只供输出封存后基线核对；不输入求解。
- [Python](../../src/verify.py) 和 [BigInt](../joint-search/replay.cjs)：独立回放。官方题面、输出 CSV 与原始运行日志留本地 experiments；仓库只保存复现代码与非题面报告。

研究实现放在本目录，编译时复制生产原生源码并应用研究专用改动到忽略的 experiments 目录；不改变默认版本、生产入口、调度器或原源码。
