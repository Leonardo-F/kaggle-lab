# Squares in Squares · 正方形装箱

将 `n=1…1000` 个可旋转的单位正方形放进尽可能小的轴对齐正方形，允许边缘接触。每题得分为 `L / √n − 1`，1,000 题求和，越低越好。[Kaggle 赛题](https://www.kaggle.com/competitions/squares-in-squares)

研究最优为 **22.691777921**（2026-12-20 S3 全量 squeeze 残余，69 题改善；此前 2026-12-19 frontier 重构为 22.691862509）；`submissions/latest.json` 与模拟器默认回放指向 **22.691780217** 的模拟器兼容版（998 题最小间隙扩到 2e-9，代价 2.3e-6）。两版均经官方 v20 本地认证，在原始十进制文本和 pandas 数值传输两条路径上接受全部 1,000 题。[研究最优 CSV](submissions/rectangular_core-score-22.691777921.csv) · [认证报告](submissions/rectangular_core-score-22.691777921-certification.json) · [模拟器版 CSV](submissions/rectangular_core-score-22.691780217.csv) · [S3 记录](docs/s3-2026-12-20.md) · [算法沿革](docs/progress.md) · [frontier 重构记录](docs/frontier-2026-12-19.md)

## 三种运行模式

从赛题目录执行。完整构造配置需要 Python 3.11+、Node.js 和支持 C++17 的 `g++`，压力优化需要 C++20。安装验证与优化依赖：

```bash
python -m pip install -r requirements.txt
```

| 模式 | 输入 | 产物 |
| --- | --- | --- |
| Independent | 方块数、种子、预算 | 现场构造的 CSV 和逐题来源。C++ 与 Node 现场搜索参数，无需存档坐标和参数表 |
| Replay | 默认最佳 CSV，或显式选择 CSV | 官方 v20 的两路认证报告 |
| Refine | 自研 CSV，经官方 v20 检查 | 用接触 LP 或压力重启精修的 CSV，以及逐次优化记录 |

```bash
python -m algorithms.solver independent --max-n 1000 --seed 42 \
  --checkpoint /tmp/squares.sqlite --output /tmp/squares.csv --report /tmp/squares-run.json
python -m algorithms.solver replay --report /tmp/squares-best-cert.json
python -m algorithms.solver replay --input /tmp/squares.csv --complete --report /tmp/squares-cert.json
python -m algorithms.solver refine --input /tmp/squares.csv --sizes 17 18 37 \
  --optimizer contact --optimizer pressure --lp-steps 2 --pressure-attempts 8 \
  --output /tmp/squares-refined.csv --report /tmp/squares-refine.json
```

独立模式可用 `--n 126` 跑单题。用 `--family` 选择构造族，`--band-trials` 限定每个整数边长的边带试验数，`--max-drop` 和 `--no-borders` 控制跨题传播。旋转裁切需显式指定 `--crop`。使用 `--stop-after 20` 时会保存最多 20 道新题，再次执行相同命令并移除该参数即可续跑和导出。

Python 接口为 `algorithms.solver.solve(n, seed=42, budget=None)` 和 `solve_all(max_n=1000, seed=42, budget=None)`，返回含坐标和来源的候选。单题及批量调用允许不同的跨题搜索范围。输入、坐标约定和调度细节见[架构](docs/architecture.md)。

## 分层实验

```bash
python experiments/benchmark.py --split dev100 --checkpoint /tmp/dev.sqlite \
  --output /tmp/dev.csv --report /tmp/dev.json
python experiments/benchmark.py --split dev100 --no-borders --compare-to /tmp/dev.json \
  --checkpoint /tmp/dev-no-borders.sqlite --output /tmp/dev-no-borders.csv \
  --report /tmp/dev-no-borders.json
```

`holdout100` 使用独立固定题号，`full` 覆盖全部 1,000 题。`--omit-family` 可排除一类构造。对照报告给出逐题成绩、改善数、退化数和预算。分层 CSV 可以直接交给 Replay 做部分认证。

## 历史复现与模拟器

11-24 的历史最佳是 22.806533542 自研基线与 11 题自研补丁的合并；12-19 的 frontier 重构把总分降到 22.691862509，12-20 的 S3 全量 squeeze 残余再降到 22.691777921（[S3 记录](docs/s3-2026-12-20.md)）。旧构造和精修命令仍可用于复现，参数表集中在 `experiments/witnesses/`。[历史复现命令](docs/progress.md#复现历次结果) · [11 题补丁来源](docs/progress.md#11-24-独立布局搜索与合并) · [frontier 重构记录](docs/frontier-2026-12-19.md)

双边带和接缝匹配可以用显式几何参数复现单题。下面两条命令直接生成坐标：

```bash
node experiments/band_phase_search.cjs 304 2 8 76 52 /tmp/packing-304.csv
node experiments/band_phase_search.cjs --joint 933 7 7 75 75.25 .991 3.14 /tmp/packing-933.csv
```

打开[单文件模拟器](simulator/SquarePackingStudio-standalone.html)可离线回放、编辑、导出或导入布局。浏览器「重算并择优」使用内置旋转构造和历史边带参数，实验搜索可现场枚举新参数。未编辑时，完整导出与认证 CSV 逐字节一致。编辑后的分数为浏览器估计。

```bash
python -m unittest discover -s experiments -p 'test_*.py' -v
python -m unittest discover -s tests -p 'test_*.py' -v
node --test experiments/test_core.cjs
python simulator/build_standalone.py
python ../../web/build/build.py
```

[重构计划](docs/refactor-plan.md) · [实测结果](docs/refactor-report.md) · [官方评分器与许可](vendor/NOTICE.md)
