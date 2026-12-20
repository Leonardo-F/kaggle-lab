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
