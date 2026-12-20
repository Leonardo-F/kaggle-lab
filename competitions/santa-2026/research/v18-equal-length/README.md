# V18 等长分解对照：复现入口

唯一实验协议：[Astra 定稿](../../docs/roadmap/next-research-plan.md)（898995a）。只研究 R，不启动 S/F/H。
现有生产入口及其职责不变：

- [raw_v18.py](../../src/algorithms/raw_v18.py)：冻结的分层、seed、原生配置、Bloom 与 raw/hub1/hub12 候选顺序。
- [beam.hpp](../../src/algorithms/native/beam.hpp)：InverseBeam 的完整方案评分与 Builder；[refine.hpp](../../src/algorithms/native/refine.hpp)：Refine 和 Orchard（refine/bands 使用）。
- [arrange.hpp](../../src/algorithms/native/arrange.hpp)：原生 rescue；[cone_graph.py](../../src/algorithms/cone_graph.py)：Python 寄存器排程。
- [P1 研究记录](../v18-p1/)：历史构造证据，只供输出封存后基线核对；不输入求解。
- [Python](../../src/verify.py) 和 [BigInt](../joint-search/replay.cjs)：独立回放。官方题面、输出 CSV 与原始运行日志留本地 experiments；仓库只保存复现代码与非题面报告。

研究实现放在本目录，编译时复制生产原生源码并应用研究专用改动到忽略的 experiments 目录；不改变默认版本、生产入口、调度器或原源码。

## 冻结执行命令（在赛题目录运行）

```sh
python research/v18-equal-length/test_metrics.py
python research/v18-equal-length/instrument.py experiments/v18-equal-length/build
python research/v18-equal-length/run.py --batch dev --puzzles data/puzzles.csv \
  --build experiments/v18-equal-length/build --out experiments/v18-equal-length/dev
# 只有 summary.json 的 passed 为 true 才允许执行复核，且实现/二进制指纹一致：
python research/v18-equal-length/run.py --batch holdout --puzzles data/puzzles.csv \
  --build experiments/v18-equal-length/build --out experiments/v18-equal-length/holdout \
  --dev experiments/v18-equal-length/dev
```

两个臂使用同一个研究二进制，以环境变量区分 A 旁记或 B 严格降低 D 才换。编译、验证分别计时；原生尝试的额外日志和 Python 尝试级审计计入本臂 CPU。影子源码、输入子集、四份程序 CSV、逐题原始日志保留在实验目录，禁止继续覆盖该目录。旧 P1 比较在四份输出双回放、封存之后执行。若工具链不同引起基线长度漂移，仍按定稿停止，不能把它解释成新机制增益。

2026-12-21 唯一开发批已结束：见 [正式实验报告](../../docs/reports/v18-equal-length/report.md)。门槛未通过，不执行 holdout 命令。
