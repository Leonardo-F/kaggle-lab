# V18 P1 后的优化器探针（2026-12-20）

状态：**探索性诊断，不是正式 P2 门槛；没有改变 H=132,487，也没有修改默认或 latest.json。**

千题 R 扩样（[full-report.md](full-report.md)）后，尝试了几条不依赖 P1 共享枢纽的优化路径，看能否把当前 H 132,487 往下推。全部只读 H 并写新的候选输出到 `experiments/v18-p2/`；父 CSV 是
`submissions/joint-best-per-puzzle-score-132487.csv`（SHA-256 `2b276c525df24f996375e3c2a8260ac0366bd3cb54634a9806ff7523e2426fc9`）。输出没有比父解更短，所以没有替换任何归档。

## 探针 1：生产 r22 优化器

命令（从 `competitions/santa-2026/`）：
```sh
python src/graph_solver.py experiments/v18-p2/e2-dev.csv --mode optimize --strategy r22 \
  --baseline experiments/v18-p2/h-e2-dev.csv --output experiments/v18-p2/r22-dev.csv \
  --jobs 1 --seed 20261210 --trials 12 --pair-budget 2000
```

- E2-dev 24 题（原路线图 E2-dev，非 V18 P1 题单；seed 20261210，trials 12，pair-budget 2000）：`improved=0`、`search_savings=0`，墙钟约 1.3 s；输出与父解逐题等长。
- 同一 24 题放大到 `--trials 60 --pair-budget 6000`：仍 `improved=0`（`invalid_graphs=496`、`compiled=0`），墙钟约 1.2 s、user 0.91 s；输出不变。
- 全量 1,000 题默认配置：`improved=0`、`search_savings=0`、`invalid_graphs=5888`、`new_recipes=24895`；墙钟 2.5 s、user 6.96 s。输出文件与 H CSV **逐字节相同**（SHA-256 `2b276c52…26fc9`）。

结论：r22 在当前 H 上没有产生任何合法更短程序；它在这套 H 上不是可用的“新收益”来源（本次没有按 P2 的等预算对照完整评价 r22 与 reconnect-multi 的优劣）。

## 探针 2：给 reconnect-multi 一个新 seed

在 E2-dev 24 题上，用冻结 V17 `multibias` 形状 `2600 17 15 5 2 9 520`、seed `604753`、`--jobs 4`、父解 H：

```sh
python research/joint-search/run.py data/puzzles.csv experiments/v18-p2/reconn-604753-dev.csv \
  --input submissions/joint-best-per-puzzle-score-132487.csv --ids experiments/v18-p2/e2-dev.ids \
  --jobs 4 --exe experiments/native-current/reconnect_multi --seed 604753 \
  --params 2600 17 15 5 2 9 520
```

结果：`optimizer_saved=0`、`optimizer_wins=0`，输出与 H 完全相同（同一 SHA-256）；用时 165.13 s 墙钟、527.01 s user CPU。E2-dev 只是 24 题样本；0 步不能证明全部 1,000 题都没有任何 seed 边际，但再次显示在 H 上继续轮换 seed 的收益已经很小。

## 探针 3：固定 H 图的重写/配方诊断

- `algorithms.cone_search.search_gain` 在 E2-dev 前 6 题、每题 2 s：无 cone 可改（stats 为空），收益 0。
- `algorithms.cone_search.search_two_level` 在 E2-dev 前 4 题、每题 5 s：均 0 收益；实际只用了 0.1–0.3 s 即结束（寻找的 cone 数 28/45/17/9，无正候选）。
- 对 H 的值集补全一步交叉配方后用 CP-SAT 做最小值集选择（48 道 dev/check 题，`ortools` 临时装在工作区忽略目录）：48/48 求解状态 `OPTIMAL`，目标值等于 H 步数。即这些题在“只使用 H 自身值 + 任取一对已有值的一步结果”的配方宇宙中没有更短解；这是诊断，不是全 1000 题证明。
- 对 56 份自产 V16/V17 历史 CSV 的源码集合做一次配方并集/闭环诊断（抽样）：`scored_0001` 的并集 MILP 最优 232=H，`scored_0002` 为 251=H；`scored_0446` 的 CP-SAT 60 s 只得到 254（>H 248），不能说明可改进。没有发现可复现的净收益，因此没有继续扩大。

## 结论与边界

- 这些探针在已测范围内没有降低 H 132,487；再加上 V18 P1 千题只得到 R +89（且 B 首候选 −2,554），我们可以合理地说：**当前能直接运行的旧优化器/参数和 P1 共享枢纽，都没有给出逼近 131,000 的新增步数。**
- 本轮不是正式的 P2 等预算对照，也没有把 24 题诊断当全量结论；未运行新的长 annealing、未下载或复用他队答案/程序，未改变 `submissions/latest.json`。
- 如果继续，下一步应是一个新的优化算子（例如长时值图退火/大邻域重建，或更强的精确配方选择）并重新预注册预算；继续在现有 reconnect/r22 上只换 seed 的预期收益已很低，建议先由用户决定方向。
