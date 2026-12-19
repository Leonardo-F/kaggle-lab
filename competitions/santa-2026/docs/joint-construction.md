# Santa 2026 联合构造与云端交接

2026-12-16 历史交接，分支 `research/santa-joint-construction`。旧归档已移入 Git 历史；新运行以 [Santa README](../README.md) 和 [V18 计划](roadmap/v18-plan.md) 为准。下面研究命令属于历史复现，需要在清理前提交 `12c4f21` 的独立、detached worktree 中运行（见 [旧 CSV 恢复](submissions-best-2026-12-20.md)），不可对当前唯一维护归档运行旧 milestone 命令。

## 结果

两份 CSV 均通过仓库独立 Python 回放和离线模拟器 BigInt 回放，各 1,000/1,000 题，最长 297 步。以下都是本地总步数，未提交 Kaggle。目标严格小于 130,000，当前还差 6,461 步。

| 归档 | 步数 | 输入范围 |
| --- | ---: | --- |
| [历史融合与重接](https://github.com/Leonardo-F/kaggle-lab/blob/12c4f213b41ac4a7ddc56b58ffe8c6aaa798f618/competitions/santa-2026/submissions/joint-hybrid-score-136460.csv) | **136,460** | 本轮独立程序、同仓库历史解及两条线的优化 |
| [从零构造与优化](https://github.com/Leonardo-F/kaggle-lab/blob/12c4f213b41ac4a7ddc56b58ffe8c6aaa798f618/competitions/santa-2026/submissions/joint-fresh-score-137137.csv) | **137,137** | 只依赖官方题面及本轮自产程序 |
| [上次千步里程碑](https://github.com/Leonardo-F/kaggle-lab/blob/12c4f213b41ac4a7ddc56b58ffe8c6aaa798f618/competitions/santa-2026/submissions/joint-milestones/joint-hybrid-score-136743.csv) | 136,743 | [当时的逐题来源](https://github.com/Leonardo-F/kaggle-lab/blob/12c4f213b41ac4a7ddc56b58ffe8c6aaa798f618/competitions/santa-2026/submissions/joint-milestones/joint-hybrid-score-136743-rows.csv)和[校验值](https://github.com/Leonardo-F/kaggle-lab/blob/12c4f213b41ac4a7ddc56b58ffe8c6aaa798f618/competitions/santa-2026/submissions/joint-milestones/joint-hybrid-score-136743.json) |

[逐题账本](reports/joint-search/rows.csv)包含原始来源、最后一次缩短、各阶段步数和程序哈希。[分阶段报告](reports/joint-search/stages.json)记录每个输入的选中数、累计引入时的节省量、二进制或检查点指纹。[汇总与完整哈希](reports/joint-search/summary.json)记录最终字节和两套解释器的核对结果。V12 默认求解器和正式发布指针均未变更。

历史 CSV 取自同仓库 [1e561ac 的 V16 Astra 归档](https://github.com/Leonardo-F/kaggle-lab/blob/1e561ac8f5786839622d5e88d283fc207ee24539/competitions/santa-2026/docs/v16-astra.md)，总计 142,224 步。其中 806 题追溯至用户 R06，71 题为 Bloom 独立构造，123 题来自本地复跑的公开算法。未引入外部现成答案。本次逐题改善 804 题、持平 196 题、回退 0 题。142,153 只有用户提供的总分，按总分相差 5,693 步。

## 收益怎样计算

下表按固定顺序逐题计算，只计每次严格缩短的部分。等长保留排在前面的程序。

| 阶段 | 总步数 | 该步净节省 |
| --- | ---: | ---: |
| V14 从题面构造 | 149,193 | 起点 |
| 加入 Astra、blind、乘积、自由基底、倍增链、商余数与分组构造，按整题择短 | 139,435 | 9,758 |
| 加入纯从零路线的导出后优化 | 137,137 | 2,298 |
| 加入原始 142,224 步历史解 | 136,915 | 222 |
| 加入历史单独优化所得 141,116 步程序 | 136,815 | 100 |
| 加入已融合再重接和联合删点的程序 | **136,460** | 355 |

从零求解器组合里包含部分构造候选的内部图交换。9,758 是新增求解器通过逐题择短产生的净收益。后处理对比以构造器导出的程序为起点。构造器内部优化开关的对照组已列入计划，未全部跑完。历史路线单独节省 1,108 步，其中只有 100 步在上表顺序中额外生效。从零最佳到最终相差 677 步，其中 322 步来自融合原始和优化过的历史解，另 355 步来自混合路线后处理。

以 142,224 为起点时，账本按四列分配 5,764 步。加入求解器的净收益为 3,784 步，独立线优化 1,525 步，历史线优化 100 步，混合线优化 355 步。这与上表起点不同，两组数字不能相加。最终 823 题根源为本轮从零解，177 题来自历史。根来源与最后缩短程序的算法分列。

## 云端直接接续

从仓库根目录进入赛题目录。需要 POSIX、Python 3.13、仓库依赖、支持 `__int128` 的 C++17 编译器和 Node.js。使用合法取得的原始 `data/puzzles.csv`，保留原始换行。仅核验与接续无需旧检查点或历史分支。

```sh
cd competitions/santa-2026
d=research/joint-search
o=experiments/cloud-work
python -m pip install -r requirements.txt
python "$d/audit.py" check docs/reports/joint-search --submissions submissions
python src/algorithms/native/build.py
python "$d/build.py" --out "$o/tools"
"$o/tools/check"
JOINT_TOOLS="$o/tools" python -m unittest discover -s "$d" -v
```

研究构建默认使用 clang++。只有 GCC 时可先设 `export SANTA_CXX=g++`。以下是两组同题号哈希抽样的试验命令。两个输入文件互相隔离。按实际 CPU 并发量调整 `--jobs`，用新名称跑去掉 `--take` 的全量实验。运行中断后同一环境可以原命令继续，完整导出后换新名称。

```sh
python -u "$d/run.py" data/puzzles.csv "$o/cloudF.csv" \
  --input submissions/joint-fresh-score-137137.csv --take 64 --jobs 2 \
  --exe "$o/tools/reconnect" --seed 604717 --params 1620 12 7 4 2 7 310
python -u "$d/run.py" data/puzzles.csv "$o/cloudH.csv" \
  --input submissions/joint-hybrid-score-136460.csv --take 64 --jobs 2 \
  --exe "$o/tools/reconnect" --seed 604717 --params 1620 12 7 4 2 7 310
python "$d/milestone.py" save "$o" submissions/joint-milestones \
  --previous 136743 --continuation cloudF cloudH
```

`--continuation` 使用分支内的两份归档和来源表，按列出的顺序读取本轮 `run.py` 的完整千题导出。所有中间父阶段均需先列出，名称使用未被原计划占用的 Python 标识符。支持直接构造、整题择短、优化和 `--take` 哈希抽样。保留每次导出的同名 JSON 和工作记录以便本地校验。每批后用累计阶段列表重新执行里程碑检查，按上一份已发出的千步里程碑更新 `--previous`。仅在累计节省至少千步或首次达标时导出。对导出的记录可执行 `python "$d/milestone.py" check "$o" <里程碑JSON路径>`。最终交付未跨阈值时，仍应显式选出全部有效结果的逐题最短程序并另存、验证和报告。

从空目录重跑纯题面路线可先用 `python "$d/batch.py" "$o" fresh2 --jobs 8`，不读历史 CSV。进一步试验的参数和依赖见 [stages.jsonl](../research/joint-search/stages.jsonl)。`mix4`、`mix6`、`mix7` 等是待执行计划，无实测分数。应把新候选与这次交接的 136,460 逐题对比。

## 复现实验范围

本地中断时额外完成的四组记录都核对了原始指纹并逐题回放。`localRich` 为 242 题中的前 230 题，`localBands` 为 211 题中的前 61 题，`localF` 为全体前 216 题，`localH` 为前 196 题去掉当时未完成的第 183 题。子集按官方顺序固定。它们只在有输出的题上参与择优。其他题沿用已验证的完整程序。构造分组和优化方法见[研究说明](../research/joint-search/README.md)。

复现这份本地交接的全部搜索需要历史提交 `1e561ac8f5786839622d5e88d283fc207ee24539`，可从同仓库 `research/santa-v16-astra` 的历史取得。无该对象时仍可运行上面的直接接续与独立求解。下列命令在赛题目录执行，工具链及生产求解器墙钟预算可能使结果有差异。

```sh
d=research/joint-search
o=experiments/repeat-local
python src/algorithms/native/build.py
python "$d/build.py" --out "$o/tools"
python "$d/batch.py" "$o" localBest --jobs 8
python "$d/audit.py" build "$o" "$o/report" --solvers localSolvers \
  --fresh localFresh --historic localHistory --best localBest
python "$d/audit.py" check "$o/report" --submissions "$o/report"
```

`capture.py` 在无原工作记录的空目录会先执行源阶段，再提取固定题号。已有不完整记录时先按原参数完成缺失的题号，不得修改指纹。不要把旧的本机可执行文件或数据库带到云端。
