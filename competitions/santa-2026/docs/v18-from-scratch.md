# V18 从零求解器 `v18` 接入（2026-12-20）

状态：**已接入 `src` 并通过千题验证；从零分数 145,865，较 `src` 原最好 V14（149,374）低 3,509 步。**

这一步把 V18 P1 的 raw 构造器与共享枢纽候选合入生产入口，形成 `graph_solver.py --version v18`。它**只读官方题面**，不使用历史 CSV、V14/Astra 组合或任何答案；没有导出后优化，调度与回放仍是原有合法性门禁。

## 结果

| 项目 | 数值 |
| --- | ---: |
| 题数 / 合法 | 1,000 / 1,000 |
| 总步数 | **145,865** |
| 最长程序 | 301 |
| 输出 SHA-256 | `8c0fe1eeb4f9fe303481bd04cb294c86f8f85130cbd0b20b42b06d17038d9e6a` |
| Python / BigInt | 一致；`validated=1000`，`puzzles_sha256=b0c70d84…500428` |
| 分层 | independent 50,722；bands 39,476；compact 55,667 |
| 每 1,000 题比较 | V14 149,374 → v18 145,865（−3,509，约 −2.35%） |

v18 的结果等于 [V18 P1 千题报告](reports/v18-p1/full-report.md) 中 A+B 逐题择短：A（原始构造）单独 146,753；加入 shared-hub 候选后 333 题严格缩短，合计 888 步，667 题保留 A。它仍比 V17 的优化后 H=132,487 和独立 F=133,345 高，因此**没有改变全局最佳归档**；当前目标仍是继续把从零与优化后的分数压低到 13 万附近/以下。

## 追加：polished `ladder44` 已把从零分数降到 140,538

在上述 raw v18 基础上，用 research 的 `ladder` 构造器 **44 次尝试、width 9、polish 44、pressure 0.57、mode 31、seed 878758**（`structured` 域：758 道 starts≤40 题）重新从题面构造，经 `choose_stages.py` 逐题回放择短。结果：

- 千题 **140,538**（1,000/1,000 Python+BigInt 一致），较 v18 145,865 再降 **5,327**；其中 713 题由 `ladder44` 严格缩短，287 题保留 v18。
- 分层：independent 50,722（未动）；bands 39,476→38,721；compact 55,667→51,095。
- 输出 SHA-256 `d16be1f9caa185ac0fef743fad8aa42284f322fe3824666f254b5573193d2d83`；证据 [summary](reports/v18-from-scratch/ladder44-summary.json)、`validation/fromscratch-v18-ladder44.*.json`。

这仍是显式研究步骤，不是默认版本；更强的 `product36`/`free96`/`rich96` 等 polished 构造仍在运行。脚本 [choose_stages.py](../research/v18-p1/choose_stages.py) 只做已验证候选的逐题择短，不会用历史答案。

## 后续合入：polished 构造 + walk/split/cascade → **137,031**

继续按“只读题面”路线合入 research 构造与图优化，全部逐题回放择短：

| 步骤 | 千题分数 | 相对上一步 | 来源 / 配置 |
| --- | ---: | ---: | --- |
| v18 raw portfolio | 145,865 | — | 已入 `src`，`--version v18` |
| + ladder44 | 140,538 | −5,327 | ladder `44 9 1 44 0.57 31`，structured 758 |
| + product36 | 140,340 | −198 | latent `36 12 1 44 0.60`，structured 758 |
| + free96 | 139,948 | −392 | cold `96 16 1 30 6 0.67`，independent 242 |
| + bands88 | 139,534 | −414 | bands `88 12 1 38 0.65 31 38`，bands 211 |
| + fwalk | 137,868 | −1,666 | walk `1260 1700 1 6 10 8500 129`，seed 334598 |
| + fsplit | 137,528 | −340 | split `2 10 23 0`，seed 871730 |
| + rich96 | 137,419 | −109 | refine `96 16 1 28 0.69 31 48`，independent 242 |
| + split2 | 137,334 | −85 | split `2 14 31 48`，seed 973611 |
| + cascade | **137,031** | −303 | cascade `720 155 8 3 1 10 8000 115`，seed 41118 |

**137,031 已比历史从零父解 F0=137,137 低 106 步**，证明新的 from-scratch 路线已追过历史从零构造父解；仍比历史独立优化后 F=133,345 高 3,686 步。最终输出 SHA-256 `4bd4c2cec21b7a03b276fe757d383d88cd73efa8925c663eb0fc4c87d52b0621`，Python+BigInt 双回放 1,000/1,000 一致，最长 295。证据：[from-scratch-chain.json](reports/v18-from-scratch/from-scratch-chain.json)、`validation/fromscratch-final.*.json`。

这些阶段目前仍在 research；下一步按用户要求把 V17 F 线（F0→多轮 reconnect→133,345）的续跑方案合入 `src`，并在新 from-scratch 基线上继续，目标是独立线约 13 万、优化器对现有 CSV 更优。

## 合入内容

- 复制 research 的 `refine.cpp`、`bands.cpp`、`ladder.cpp`、`ladder.hpp`、`latent.hpp` 到 `src/algorithms/native/`；`native/build.py` 的 KERNELS 由 15 增至 18，并加入对应的 smoke 输入（`refine`/`bands`/`ladder` 使用 `limit 1 1 0 3 9` 的零图协议）。
- 新增 [algorithms/raw_v18.py](../src/algorithms/raw_v18.py)：按题面特征选 `richraw`/`bands88raw`/`compactraw` 的 8 次、零 polish 配置；调用原生构造器并调度回放；用 Bloom `global_basis` 排名筛出覆盖 2–3 个目标的共享枢纽，运行 top1 与 top1+top2 两个候选，最后全部交给 `solver.choose` 逐题取短。
- [algorithms/solver.py](../src/algorithms/solver.py)：新增 `RAW_VERSION="v18"` 与路由 `{"raw": search_v18}`；默认 `SOLVER_VERSION` 仍为 v12，v18 是显式版本。
- [tests/test_solver.py](../tests/test_solver.py)：KERNELS 数量断言更新为 18，并新增 v18 路由 smoke 测试。
- 千题输出/验证留在本地 `experiments/v18-src/`；机器可读与回放证据在 [reports/v18-from-scratch/summary.json](reports/v18-from-scratch/summary.json) 和 `validation/`。

## 复现

从 `competitions/santa-2026/`：

```sh
python src/algorithms/native/build.py
python src/graph_solver.py data/puzzles.csv --version v18 --jobs 8 \
  --output experiments/v18-src/full-v18.csv
python src/verify.py data/puzzles.csv experiments/v18-src/full-v18.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v18-src/full-v18.csv
```

V17 本身不是从题面求解版本：它从 F0=137,137 / H0=136,460 接续多轮重接与融合；`reconnect-multi` 是显式优化器策略，需要 `--baseline`。它与 v18 的从零结果不在同一口径。下一步先用 v18 作为新的从零起点，接 V17 优化器做小批/千题优化对照，再继续把研究线的更强构造组合并入 `src`，直到两个目标都达标。


## 再续：V17 F 序列后到 133,287（低于历史 F=133,345）

将上述 137,031 作为新的从零父解，按 V17 独立 F 序列继续 10 轮 reconnect（R04→R27，R23 跳过、R25 全量）：最终 **133,287**，1,000/1,000 Python+BigInt 合法。它比历史从零 F0 137,137 低 3,850，并比历史独立优化后 **F=133,345 低 58**；因此新的从零求解器路线本身已强于历史从零结果。与当前最佳逐题择短得 **131,801**（仍在 v21 pass3）。详见 [V17-F 接入](v17f-src-continuation.md)、[full-chain-summary](reports/v17f/full-chain-summary.json)。
