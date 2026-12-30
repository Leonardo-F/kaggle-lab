# Santa 2026 · The Elf Calculator

用加、减、乘、整除编写最短算术程序：每题有初始值、目标值、寄存器与数值上限。目标只需在任意时刻出现一次（初值也算）。每个中间值必须为正整数且不越界。官方 1,000 题指令总数越低越好。

## 当前状态与分数口径

| 口径 | 本地成绩 | 含义 |
| --- | ---: | --- |
| R：纯构造裸分 | 146,753 / 146,664（A/B 千题） | 禁用内外图改写，只构造、合法调度；V18 P1 千题 B 仅 +89，B 单构造更差；当前逐题最佳 V18 归档 131,590，见 [千题报告](docs/reports/v18-p1/full-report.md) |
| **V18 从零版本（`--version v18`）** | **145,865** | raw 构造 + 共享枢纽候选逐题择短（无历史/无优化）；1,000/1,000 双回放，较 V14 149,374 低 3,509，见 [V18 从零接入](docs/v18-from-scratch.md) |
| **V19 从零版本（`--version v19`）** | **137,031** | 在 v18 上合入 ladder44/product36/free96/bands88、fwalk、fsplit、rich96、split2、cascade，逐题择短；比历史从零父解 F0=137,137 低 106，仍高于 F=133,345。阶段链已接入 `src` 并完成千题认证：1,000/1,000 双回放，输出与研究链逐字节相同（SHA-256 `4bd4c2ce…`），见 [V19 从零接入](docs/v19-from-scratch.md) |
| 默认 V12 | 155,443 | 1,000 题从题面独立求解，含自身构造/搜索，不能当作 R |
| S：联合构造导出 | 139,435 | 历史独立构造组合，含部分内层图交换，不是 R |
| F：V17 独立优化 | 133,345 | 137,137 步独立父解经 11 次接续优化，未混入历史答案 |
| H：V17 历史融合归档 | **132,487** | 136,460 步融合父解经多轮优化与 F 融合；V17 前一代逐题最优归档 |
| **V18 逐题最优归档（当前最佳）** | **131,590** | V17 H 132,487 + 新从零 137,031（V17 F 续跑 R04–R27 至 133,287）+ H 重接 + v21.6 值集合退火多轮，逐题严格取短；最长 290，1,000/1,000 双回放；`latest.json` 指向，见 [V18 报告](docs/reports/v18.json) 与 [v21 优化器](docs/v21-optimizer.md) |

F/H 均已通过官方千题 Python 与 BigInt 双回放，非 Kaggle 榜单分数；目标严格低于 130,000 尚未达到。当前 [latest.json](submissions/latest.json) 指向 **V18 逐题最优归档 131,590**（[submissions/joint-best-per-puzzle-score-131590.csv](submissions/joint-best-per-puzzle-score-131590.csv)，正式报告 [v18.json](docs/reports/v18.json)），它由历史 H、新从零与 v21 退火逐题融合得到，不是新的独立从零求解器代际。现有 V17 多根重接在生产 CLI 中是**显式可选优化器**；默认 V12 与默认优化策略 r22 保持原样。详见 [V17 历史记录](docs/v17-2026-12-19.md)、[逐题来源及归档整理](docs/submissions-best-2026-12-20.md)、[V18 P1 小批报告](docs/reports/v18-p1/report.md)、[V18 从零版本](docs/v18-from-scratch.md)、[V19 从零接入](docs/v19-from-scratch.md) 与 [V18 计划](docs/roadmap/v18-plan.md)。

下一轮 R 研究入口：[V18 等长分解对照](research/v18-equal-length/README.md)，遵循 [冻结定稿](docs/roadmap/next-research-plan.md)，与默认生产版本隔离。

## 运行

从仓库根目录进入 `competitions/santa-2026/`。需要 POSIX（Linux/macOS）、支持 `__int128` 的 C++17 编译器、Python（推荐 3.13），双回放另需 Node.js。官方题面自行放入本地 `data/puzzles.csv`；Kaggle 规则不允许再分发 Competition Data，因此 `data/` 不提交 Git。练习集或官方格式子集也可运行。

```bash
python -m pip install -r requirements.txt
# CLI 自动编译；可选提前构建或显式指定 SANTA_CXX=g++
python src/algorithms/native/build.py
```

### 1. 从零独立求解

```bash
python src/graph_solver.py data/puzzles.csv --jobs 4 --output experiments/fresh.csv
python src/verify.py data/puzzles.csv experiments/fresh.csv
```

默认 V12（`r8`、`basis`、`adaptive` 三组）不读答案 CSV。`--version v11` 运行前两组；显式实验版本及其历史验收见 [V12](docs/v12-preview-acceptance.md)、[V13](docs/v13-r08.md)、[V14](docs/v14-r09.md)（V14 需 `--families`）、[V16 源码入口](src/algorithms/solver.py)。V18 新接入的 raw 组合用 `--version v18`：只读题面，运行 richraw/bands88raw/compactraw 的 8 次零 polish 构造与 Bloom 共享枢纽候选，逐题择短；千题 145,865，见 [V18 从零接入](docs/v18-from-scratch.md)。V19 的从零阶段链用 `--version v19`（v18 raw → ladder44 → product36 → free96 → bands88 → fwalk → fsplit → rich96 → split2/cascade），研究链千题 137,031，接入与认证状态见 [V19 从零接入](docs/v19-from-scratch.md)。

另有可选纯自研组合：V14 R09 与 Astra V16 分别从题面构造（V14 需 id,family 标签），逐题择短后接图交换；不读取历史程序。

```bash
python src/portfolio_solver.py data/puzzles.csv --families data/families.csv \
  --work-dir experiments/pure-portfolio --output experiments/portfolio.csv --jobs 4
```

中断后用相同参数加 `--resume`。仅在新工作目录显式加 `--allow-missing-v14` 才允许以本次 Astra 补 V14 缺题；摘要区分覆盖率，不能把该结果称为纯 V14。

### 2. 接续 V17 多根重接优化

```bash
python src/graph_solver.py data/puzzles.csv --mode optimize --strategy reconnect-multi \
  --baseline experiments/fresh.csv --jobs 4 \
  --checkpoint experiments/v17.sqlite --output experiments/v17.csv
python src/verify.py data/puzzles.csv experiments/v17.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v17.csv
```

亦可把 `--baseline` 换成当前最佳 [V18 131,590 CSV](submissions/joint-best-per-puzzle-score-131590.csv) 或前一代 [H 132,487 CSV](submissions/joint-best-per-puzzle-score-132487.csv)，但输出仍属历史融合路线。独立 F 的 133,345 CSV 可从 Git 恢复到本地实验目录：

```bash
mkdir -p experiments
git show 12c4f21:competitions/santa-2026/submissions/joint-fresh-score-133345.csv > experiments/f-133345.csv
```

输入须为覆盖所选题的合法 `id,program` CSV。可重复传 `--candidate`，逐题先选最短（等长保留先项），再重接；候选融合与实际优化净收益分别计账。默认 V17 配置是 seed 604731、2600 trials、固定 width 17 / mode 15 / roots 5 / slack 2 / polish 9 / restart 520；只需指定策略即可运行一次冻结配置。`--trials 1` 可做接口冒烟（不代表优化效果），`--seed` 可复现指定种子；不接收 `--pair-budget`。每题 C++ 候选图由 Python 调度和回放，只在严格缩短且合法时替换；失败保留合法输入并记账。原始图搜索代码和 53 轮历史仍在 research/ 与 Git 中，不是生产依赖。[接入细节和验收](docs/v17-src-acceptance.md)。

未指定策略的 `--mode optimize` 仍使用 r22；`--mode hybrid`（不支持 reconnect-multi）同时运行独立求解器与现有优化器。见 [R22 验收](docs/v15-r22.md)。

#### V17 独立 F 线的 11 轮冻结续跑（`--strategy v17-f`）

如果要把 V17 研究中“F0=137,137 → 11 轮 reconnect → F=133,345”的整条序列接在一份显式基线上：

```bash
python src/graph_solver.py data/puzzles.csv --mode optimize --strategy v17-f \
  --baseline experiments/f0.csv --jobs 8 --output experiments/v17f.csv
```

`v17-f` 按 V17 记录冻结 `reconnect`/`reconnect_multi` 的 11 组 seed、trials、profile（R04–R27），逐题串行执行；不接收 `--seed/--trials/--pair-budget`。基线可以是历史 F0 或新 from-scratch 输出；它是优化器策略，不是 `--version` 独立构造器。R19/R23 在生产入口对全量运行（历史只跑活跃子集），因此不保证逐字节等于 133,345。新增原生 `reconnect` kernel（KERNELS 18→19）与定向测试/4题实跑见 [V17-F 接入记录](docs/v17f-src-continuation.md)。

### 3. 断点及抽样

首跑指定新 `--checkpoint`；中断时用原命令加 `--resume`，不要修改题面、父 CSV、策略、预算或源码。可用 `--stop-after N` 限制新组任务而不导出，恢复时移除此参数。V12 每题三组、V11 两组、V13/V14 与优化/混合每题一组。schema 7 绑定全部生产源码、构建工具链和二进制、Python 环境、输入和配置；旧检查点回到对应提交。 `--split dev/holdout` 仅接受原始官方题面哈希，输出仅含选中题（回放请使用对应题面子集）。默认 `all`。MILP 墙钟预算与工具链差异可能改变结果。

## 离线回放及报告

打开 [simulator.html](src/simulator.html)，导入官方题面和合法程序 CSV。在 Python 版本回放栏使用相应槽位，或新增会话内自定义标签（例如 V17 F 133345、V17 H 132487、自己的续跑结果）。选同一题号比较指令数、合法性、共享值与重算，并逐步观察寄存器。默认 V12 槽位、内置 JS 教学求解行为不变；网页不运行原生 V17 优化，数据不上传、不持久化。CLI 的 BigInt 回放命令见上。

[互动报告](Santa-2026-Interactive-Report.html) 可单文件离线打开，正文来自 [学习路径](docs/learning-path.md) 与 [进阶课](docs/method-lab.md)，历史证据见 [算法演进](docs/algorithm-evolution.md)。更新正文、模拟器或报告数据后重建，勿手改生成文件：

```bash
python -m pip install -r docs/requirements-docs.txt
python docs/build_report.py
python docs/build_report.py --check
python ../../web/build/build.py --check
```

修改生产源码后按 [Web 审核流程](../../web/build/README.md) 先核对回放再显式刷新源码指纹。

## 目录、证据与后续研究

- `src/graph_solver.py` 是通用 CLI；`checkpoint.py` 负责批处理、SQLite 与独立验证后导出；`algorithms/` 按构造、算术图、调度及优化职责组织（`reconnect.py` 与 `native/reconnect_multi.cpp` 为 V17 接入；`raw_v18.py` 与 `native/{refine,bands,ladder}.cpp` 为 V18 从零接入；`staged_v19.py` 与 `native/{cold,split,cascade,walk,latent}.cpp` 为 V19 阶段链接入）。
- `src/verify.py` 独立验证；`src/merge_submissions.py` 和 `src/best_of_submissions.py` 是归档后处理，不参与独立求解。
- `research/` 是历史研究、原始构建及复现；`docs/` 是 [历史进展](docs/progress.md)、[版本证据](docs/reports/README.md)、[V17 53 轮](docs/v17-2026-12-19.md) 与 [V18 研究计划](docs/roadmap/v18-plan.md)。旧 CSV 从清理前提交 `12c4f21` 恢复，见 [归档索引](docs/submissions-best-2026-12-20.md)。
- `submissions/` 维护当前 [131,590 步 V18 逐题最佳](submissions/joint-best-per-puzzle-score-131590.csv) 并保留前一代 [132,487 步 V17 归档](submissions/joint-best-per-puzzle-score-132487.csv)，均不等于默认 solver 出分。所有官方题面、运行缓存、SQLite、编译产物留在本地。

## 测试

```bash
python -m unittest discover -s tests -v
node --test tests/test_replay.cjs
python -m unittest discover -s ../../web/tests -p 'test_*.py' -v
python docs/build_report.py --check
python ../../web/build/build.py --check
```

可选离线桌面/手机浏览器实测：`python tests/check_workshop_browser.py --chromium /path/to/chromium --puzzles data/puzzles.csv`（需 Playwright）。

[Kaggle 题面](https://www.kaggle.com/competitions/santa-2026/overview) · [数据格式](https://www.kaggle.com/competitions/santa-2026/data)
