# V17 F 线多轮续跑接入 `src`（`--strategy v17-f`）

状态：**源码已接入并做过定向测试与 4 题实跑；完整千题重跑/文档刷新仍在进行。**

## 为什么需要这个入口

V17 的独立 F 线从 `F0=137,137` 出发，经过 11 轮 `reconnect`/`reconnect_multi` 到 `F=133,345`。之前的 `src` 只接入了单轮 `reconnect-multi` 算子，没有把这条多轮序列合入，因此 `src` 不能复现 V17 的独立优化路线。本入口补上这部分：把 11 轮冻结的 seed/预算/profile 作为 `graph_solver.py --mode optimize` 的一个策略执行。

## 使用方式

```sh
python src/graph_solver.py data/puzzles.csv \
  --mode optimize --strategy v17-f --baseline <from-zero-or-F0.csv> \
  --jobs 8 --output experiments/v17f-out.csv
python src/verify.py data/puzzles.csv experiments/v17f-out.csv
```

`v17-f` 是**优化策略**，不是 `--version` 的独立构造器。`--seed`、`--trials`、`--pair-budget` 不允许覆盖冻结预算；`--mode hybrid` 也不允许。基线可以是历史 F0（从零父解）或本次新构造的 from-scratch 结果。

## 冻结的 11 轮

参数顺序与 V17 研究相同：`trials width mode roots slack polish restart`；题子种子仍为 `(seed + sha256(JSON(id))[:8]) & 0xffffffff`。

| 轮 | kernel | seed | trials | profile (width, mode, roots, slack, polish, restart) |
| --- | --- | ---: | ---: | --- |
| R04 | reconnect | 604717 | 1620 | 12, 7, 4, 2, 7, 310 |
| R06 | reconnect | 604718 | 1620 | 12, 7, 4, 2, 7, 310 |
| R09 | reconnect | 347019 | 2600 | 17, 7, 5, 2, 9, 520 |
| R11 | reconnect | 604722 | 2600 | 17, 7, 5, 4, 9, 520 |
| R14 | reconnect | 604723 | 2600 | 17, 7, 5, 2, 9, 520 |
| R17 | reconnect_multi | 604724 | 2600 | 17, 15, 5, 2, 9, 520 |
| R19 | reconnect | 604725 | 2600 | 17, 7, 5, 2, 9, 520 |
| R21 | reconnect_multi | 604725 | 2600 | 17, 15, 5, 2, 9, 520 |
| R23 | reconnect | 604726 | 2600 | 17, 7, 5, 2, 9, 520 |
| R25 | reconnect | 604726 | 2600 | 17, 7, 5, 2, 9, 520 |
| R27 | reconnect_multi | 604727 | 2600 | 17, 15, 5, 2, 9, 520 |

与历史 V17 相比，R19/R23 原研究只对“活跃/非活跃”题号子集运行；生产 `v17-f` 对全量运行这两个 seed（原尝试的超集），其余轮次一致。它**不保证与历史 F=133,345 逐字节相同**；以当前基线上的实际输出和双回放为准。

## 代码与验证

- 新增 [algorithms/v17f.py](../src/algorithms/v17f.py)：冻结序列与逐题多轮执行；每轮只有严格更短且回放合法才接受。
- [algorithms/reconnect.py](../src/algorithms/reconnect.py) 抽出单轮 `_reconnect_once`，同时支持 `reconnect` 与 `reconnect_multi` 两个原生 kernel；原 `reconnect-multi` 默认行为不变（仍为 multibias profile、默认 seed 604731、trials 2600）。
- 新增原生源 [native/reconnect.cpp](../src/algorithms/native/reconnect.cpp)、[native/reconnect.hpp](../src/algorithms/native/reconnect.hpp)（与 research 逐字节相同）；KERNELS 18→19；补 smoke 输入。
- 定向回归：`python -m unittest tests.test_reconnect tests.test_solver.SolverTest.test_v18_raw_route -v` → **7 tests OK**（包含 11 轮 mock、fallback、CLI checkpoint）。
- 真实 CLI 4 题 smoke（`scored_0537/0798/0597/0061`，基线 11 步）：`--strategy v17-f` 2.1 秒，11×4 次原生调用、44 compiled、0 失败、输出 11 步不变；只验证接线与合法性，不代表收益。
- 千题收益验证正在：在本次新 from-scratch 137,031 基线上按同一序列运行（研究工具 R04 进行中），随后再决定是否将该版本作为新的显式 from-zero/continuation 入口。

## 验证边界

- 还没有用 `v17-f` 对 F0 做完整 11 轮千题复跑并声明复现 133,345；不能把“代码接入”说成“已复现历史 F”。
- 也没有改变 `submissions/latest.json`、默认 `SOLVER_VERSION` 或当前唯一归档 H=132,487。
- `docs/reports/v17.json` 与 H 的 `latest.json` 指针保持原样；该策略是优化器入口，不冒充新的独立构造版本。

## 千题实测进展（新 from-scratch 137,031 基线）

实际用研究 `run.py` 按同一 R04→R27 参数序列运行（`src --strategy v17-f` 的完整千题复跑仍待结束）：

| 轮 | 基线 | 结果 | 净省 | 严格改善 | 与当前 H 逐题择短 |
| --- | ---: | ---: | ---: | ---: | ---: |
| R04 | 137,031 | **135,296** | −1,735 | 676 | 132,389（51 题省 98） |
| R06 | 135,296 | **134,821** | −475 | 311 | 132,340（74 题省 147） |

两轮均有 Python + BigInt 1,000/1,000 回放一致；历史同序列 R04/R06 为 135,330/134,835，新基线到 R06 已比历史低 14 步。R09（reconnect-long，seed 347019，trials 2600）正在运行；后续按 R11→R14→R17→R19→R21→R23→R25→R27 继续。逐轮证据在 [r04-r06-summary.json](reports/v17f/r04-r06-summary.json) 与 `reports/v17f/validation/`。


## 完整续跑结果（新 from-scratch → 133,287，低于历史 F）

按 V17 F 序列从 137,031 依次运行（R23 因与 R25 同 seed 且历史仅子集，本序列跳过 R23；R25 用 seed604726 全量）：

| 轮 | 分数 | 本轮节省 |
| --- | ---: | ---: |
| R04 | 135,296 | 1,735 |
| R06 | 134,821 | 475 |
| R09 | 134,301 | 520 |
| R11 | 133,987 | 314 |
| R14 | 133,807 | 180 |
| R17 | 133,573 | 234 |
| R19 | 133,494 | 79 |
| R21 | 133,406 | 88 |
| R25 | 133,360 | 46 |
| R27 | **133,287** | 73 |

**133,287 比历史从零父解 F0=137,137 低 3,850 步，并首次比历史独立优化后 F=133,345 低 58 步**（本序列从 137,031 新的从零基线出发，没有使用历史答案）。每轮 Python+BigInt 双回放均 1,000/1,000 合法；逐轮 SHA 与合并记录见 [full-chain-summary.json](reports/v17f/full-chain-summary.json)。

把 133,287 与当前最佳逐题取短后为 **131,801**（R27 作用后，16 题省 18；见 `reports/v17f` 相关记录）；随后 v21 pass3 正在跑。此分数仍高于目标 130,000；默认版本未改。其后与 v21 多轮结果继续逐题融合，最终 131,590 于 2026-12-20 晚提升为 V18 当前最佳归档（`submissions/latest.json` 已指向 [v18.json](reports/v18.json)）。
