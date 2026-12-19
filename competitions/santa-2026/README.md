# Santa 2026 · The Elf Calculator

用加、减、乘、整除编写最短算术程序。每题给出初始值和目标值，计算器有 48 个寄存器。每个目标只需在任一时刻出现一次，初值也算。所有中间值必须是正整数，且不得超过该题的上限。总分为 1,000 道计分题的指令数之和，越低越好。

当前默认命令行求解器是 **V12**。三组候选从官方千题独立生成，本地回放确认 **1,000/1,000 合法，155,443 步**。同一次运行只取原有两组为 158,955 步，加入自适应组省 3,512 步（2.21%）。用 `--version v11` 可运行原两组。详见 [V12 全量验收与复现](docs/v12-preview-acceptance.md)。

研究分支已有两份 **V17 最终**千题双回放归档：独立 F [**133,345 步**](submissions/joint-fresh-score-133345.csv)、历史融合 H [**132,487 步**](submissions/joint-hybrid-score-132487.csv)（从交接的 137,137 / 136,460 继续优化而来，距 130,000 目标还差 3,345 / 2,487）。全部尝试与复现见 [V17 研究总结](docs/v17-2026-12-19.md)；交接起点、逐题贡献见[联合构造](docs/joint-construction.md)与[云端 Work 提示词](docs/cloud-work.md)。默认版本和正式发布指针不变。

## 互动算法报告

下载 [Santa-2026-Interactive-Report.html](Santa-2026-Interactive-Report.html) 后用浏览器离线打开。五关围绕同一道题展开：构造合法程序、改写共享依赖、安排寄存器、理解候选搜索、改变约束并独立验证。第二遍按共同数学问题组织试商、路径联合、限额修复与配对消融实验，版本号用于追溯。成绩和工程验收收在档案中，模拟器保留历史回放。

课程正文来自 [学习路径](docs/learning-path.md)；[算法演进](docs/algorithm-evolution.md)仍保留完整历史，并用于构建时校验成绩，工程验收见[等价重构验收](docs/refactor-acceptance.md)。HTML 已用固定文档依赖在本机重建，`--check` 与测试保证它与 Markdown、报告数据和模拟器同步。`docs/build_report.py` 从学习路径、进阶课与算法演进 Markdown、`docs/report_template.html`、`docs/workshop.js`、`docs/reports/*.json`、`submissions/latest.json` 和原始模拟器生成报告：数学公式在构建期转成 MathML，图片内嵌为 data URI，`--check` 用于发现过期产物。构建依赖固定为 `Markdown==3.10.2` 与 `latex2mathml==3.81.1`，生成的报告不需要网络或客户端公式渲染器。

```bash
python -m pip install -r docs/requirements-docs.txt
python docs/build_report.py
python docs/build_report.py --check
```

## 离线模拟器

下载 [simulator.html](src/simulator.html)，用浏览器打开。输入初始值、目标值和数值上限后，即可逐步查看指令、计算结果和寄存器状态。结果等于目标值时会在页面标出。可复制 JSON 指令或打印结果。

在 **Python 版本回放** 区导入官方题目 CSV，再把各版本实际输出放入 V1–V14、V15 研究记录及历史融合槽位。默认选中 **V12**；选同一题号即可比较合法性、指令数和计算图规模（唯一中间值、共享值、重算步），切换版本查看寄存器并逐条回放。导入文件时会显示该 CSV 的总步数、覆盖题数、未知题号、无法解析的程序和未提供程序的题数。导入 [V10 提交 CSV](submissions/elf-calculator-independent-v10-score-164306.csv) 可逐题回放真实 V10 结果并显示 164,306 步总分。

V1–V10 对应历史 CSV。V11–V14、V15 研究和历史融合槽位初始为空，需导入本地程序。冻结研究或逐题合并的结果可用独立的**会话内自定义标签**（1–40 字符、不可与已有标签重复）。自定义数据不上传、不持久化；内置槽位不可删除。自定义题使用页面内置的 JavaScript 教学求解器。

## 当前算法：独立求解

使用 POSIX（Linux 或 macOS）、C++17 编译器（支持 `__int128`，参考工具链 GCC）及 Python。依赖采用冻结研究环境的 NumPy/SciPy 版本，推荐 Python 3.13。官方输入放在本地 `data/`，不提交到 Git。V12 从初值和目标独立生成多图组合（`r8`）、自由基底（`basis`）与自适应（`adaptive`）三组候选，回放后取最短的合法程序。自适应组包含限时快照合成、分数索引、图联合和两轮邻域修复。

```bash
python -m pip install -r requirements.txt
# 可选：提前编译，CLI 也会自动检查/构建内核
python src/algorithms/native/build.py
python src/graph_solver.py data/puzzles.csv --jobs 4 --output experiments/current.csv
python src/verify.py data/puzzles.csv experiments/current.csv
```

省略 `--version` 与显式 `--version v12` 使用相同的候选顺序、搜索参数和预算。切回两组求解时使用 `--version v11`，另指定输出和检查点路径。

### V15 R22 答案优化

默认命令继续独立求解。`--mode optimize --baseline baseline.csv` 明确从导入的合法程序开始。`--mode hybrid` 也运行所选的独立求解路线，将自产候选送入同一优化器。额外来源用可重复的 `--candidate` 声明。[验收、分数口径与命令](docs/v15-r22.md)。

### V14 R09 实验路线

`--version v14 --families data/families.csv` 先自产 V13 R08 起点，再运行冻结的 R09 后处理。家族 CSV 提供 `id,family` 两列。冻结后处理千题 **149,374 步**，本地历史逐题择优 **148,792 步**。见 [冻结验收、分数口径和复现](docs/v14-r09.md)。

### V13 R08 实验路线

`--version v13` 启用结构配方、同题图联合与单值集搜索。冻结千题独立为 **149,718 步**，与历史逐题择优为 **149,096 步**。见 [冻结成绩、验证范围与复现](docs/v13-r08.md)。

### 断点与固定抽样

```bash
python src/graph_solver.py data/puzzles.csv --jobs 4 --checkpoint experiments/current.sqlite --output experiments/current.csv --stop-after 32
python src/graph_solver.py data/puzzles.csv --jobs 4 --checkpoint experiments/current.sqlite --output experiments/current.csv --resume
```

`--stop-after` 限制新组任务数（V12 每题三组，V11 两组，V13、V14 与优化、混合模式各一组），有该参数时不导出。`--split dev` 或 `--split holdout` 要求原始官方 CSV 的 SHA-256 完全匹配，使用独立检查点与输出文件。默认 `all` 可运行任意练习或正式输入。

检查点 schema 7 绑定版本、候选组、输入、固定分组、生产源码、编译器、原生构建参数、二进制及 Python 环境。恢复时核对指纹，并重新回放每个已完成组的程序。全题完成且独立验证通过后才原子导出。V11、V12、V13 和 V14 使用各自的检查点，V14 同时绑定所选题的家族标签。优化和混合模式另记录所选策略、种子、预算及各输入 CSV 的哈希。升级前的检查点应回到创建它的提交续跑。MILP 有墙钟时限，环境与负载可能改变结果。

## 源码结构

```text
src/
├── graph_solver.py              # 唯一 CLI
├── checkpoint.py                # 唯一批处理、SQLite、导出逻辑
├── verify.py                    # 独立合法性验证
├── merge_submissions.py         # 归档后处理，不进入求解流程
├── simulator.html              # 历史与当前程序回放
└── algorithms/
    ├── solver.py                # 当前组合算法、候选择优
    ├── portfolio.py             # 图构造、超图合并、MILP、局部合成
    ├── basis.py                 # 自由基底及三步/四步合成
    ├── construct.py             # 原生内核调用和图协议
    ├── graph.py                 # DAG 编译
    ├── schedule.py              # 寄存器压力调度、共享候选评价
    ├── schedule_local.py        # 调度次序局部搜索
    ├── optimize.py              # 限时超图 MILP
    ├── common.py                # 算术与内部回放
    ├── splits.json              # 原冻结分层 ID 与官方输入哈希
    ├── adaptive.py              # 自适应起始候选
    ├── structural.py            # R08 结构识别
    ├── structural_recipes.py    # R08 联合配方
    ├── structural_search.py     # R08 候选组与集合搜索
    ├── construction_budget.py   # 原生计算预算与快照恢复
    ├── repair.py                # 独占与共享依赖邻域
    └── native/                  # C++17 算法内核及构建
```

八个原生内核保持冻结研究源码字节一致：`order`、`factor`、`bilayer`、`congruence`、`hyper`、`synth`、`basis`、`synth_extended`。编译产物位于 `experiments/native-current/`，不入库。V12 复用因式与超图内核，另构建两种分数索引二进制 `bloom`、`rational` 和快照合成二进制 `snapshot_synthesis`。R08 的集合搜索使用 `set_walk`。

详见[V11 架构迁移记录](docs/current-architecture.md)和[V11 数学构造](docs/v11/README.md)。未来算法优化直接修改职责模块，通过 Git 提交或标签保留历史，而非新增一套 `v12.py`。

## 历史归档

[正式发布指针](submissions/latest.json)为 V17 逐题最优归档（**132,487** 步；唯一维护 CSV 为 [`joint-best-per-puzzle-score-132487.csv`](submissions/joint-best-per-puzzle-score-132487.csv)，等于 V17 H 线，详见 [submissions 整理记录](docs/submissions-best-2026-12-20.md)）。V11 冻结研究为 158,955 步，冻结 V12 为 156,567 步。将已有 V1–V12 历史存档与集成版的程序逐题择优得到 155,157 步，属于本地后处理。版本出处与验证范围见 [算法演进](docs/algorithm-evolution.md)和 [V12 验收](docs/v12-preview-acceptance.md)。

## 测试

```bash
python -m unittest discover -s tests -v
node --test tests/test_replay.cjs
python -m unittest discover -s ../../web/tests -p 'test_*.py' -v
python docs/build_report.py --check
python ../../web/build/build.py --check
```

离线学习页的浏览器验收可在装有 Playwright 的环境单独运行。它把生成页复制进空目录，断网走完桌面与手机交互，并用独立验证器核对小题程序。可选的 `--puzzles` 只抽三个真实题号回放 V8、V10，无需运行比赛求解器。

```bash
python tests/check_workshop_browser.py --chromium /path/to/chromium --puzzles /path/to/puzzles.csv
```

[历史实验与验证记录](docs/progress.md) · [公开前沿对比与搜索实验](docs/frontier-analysis.md) · [Kaggle 题面](https://www.kaggle.com/competitions/santa-2026/overview) · [数据格式](https://www.kaggle.com/competitions/santa-2026/data)

### 纯自研组合求解（可选）

同一题分别由 V14 R09 和 Astra V16 从零构造，逐题选更短的合法程序，等长时保留 Astra，再用自研图交换优化器续搜。无需历史提交或第三方求解器。V14 的 `--families` 仍需提供仅包含题号和类别的标签文件。默认求解器和既有独立、优化、混合入口不变。

```bash
python src/portfolio_solver.py data/puzzles.csv --families data/families.csv \
  --work-dir experiments/pure-portfolio --output experiments/portfolio.csv --jobs 4
```

中断后用相同参数加 `--resume`。工作目录保存每路的检查点、已验的中间结果和输入指纹。不要手动向该目录加入历史程序。最终 CSV 仅在独立验证通过后导出。相较 V14 单跑，这条路线需要额外运行另一路求解器和一轮优化。

严格模式要求两路各自覆盖所有题。若 V14 构造在少数题上失败，可在**新工作目录**显式加 `--allow-missing-v14`：仍从零运行两路，保留 V14 当次通过回放的结果，缺题使用同次运行的 Astra。输入、检查点或验证错误不会触发这个回退。最后一步仍对完整 CSV 独立验收；输出摘要中的 `v14_covered` 与 `v14_missing` 区分覆盖率。严格和回退模式的工作目录不能混用，也不能把回退结果当作纯 V14 成绩。
