# v22 roadmap ①：按编译后的步数选择从零构造（V19 对照）

状态：**dev 小样本 24 题未确认（B 比 V19 多 9 步），按预冻结协议不宣称机制成立；
holdout 100 题按用户要求补跑作 report-only 复核（数字见第 4 节）。**

- 输入：官方 `data/puzzles.csv`（SHA-256 `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`）；
  本文件中的 A 是已认证的 V19 `--version v19` 千题输出
  `experiments/v19-full/v19.csv`（137,031，SHA-256 `4bd4c2ce…b0621`）；
  B 是从零链上只改“同批构造候选的选择打分”的对照。全过程只读官方题面。
- cohort：`research/v22-roadmap/cohorts.json` 的 dev 24（independent/bands/compact 各 8）
  与 holdout 100（24/21/55）。二者按固定 hash 排序冻结，且排除了所有旧实验
  （旧六批、P1、等长、cone-count、joint-pair、mixed-bridge、shift-join、
  v21-regpressure 等）用过的题。设计用的例子（`scored_0001` 等）也在排除表里。
- 本轮没有 shift-join、没有寄存器放松、没有扫种子。

## 1. 问题与证据：现有 price 打分确实会把更短的候选排掉

V19 的 `InverseBeam` 在 `consider` 里用 `price(graph) = 图节点数 + busy 操作数的持久罚分`
（再加 `rng.unit()*noise`）选每个目标的方案。编译发生在 Python 侧：
`cone_graph.schedule` 对候选图做无溢出寄存器调度并返回程序；它的长度就是被选中方案真
正贡献的步数。**现有打分没有直接看这个数。**

诊断（行为不变的影子源码，只在 `consider` 旁记 `(size, price)`，仍在
`experiments/v22-roadmap/fromzero/scorebuild/` 构建，源码在
`research/v22-roadmap/fromzero/scoredump.hpp`、`scorebuild.py`）：

- 在 dev 24 题上跑 V18 raw 阶段的 `refine`（8 次尝试，原 cfg、原 seed），组内每个
  `solve` 调用收集全部 `consider` 候选；`@end` 之后 `Refine::improve` 追加的候选仍归
  本次调用。
- 结果：**5,406 个 solve 调用中有 222 个（4.1%）存在“候选的节点数更小，且旧 price 不
  高于旧胜者 price”的情况**（`diagnose-dev.json`）。若只在这一次局部改判，共可少 234
  步（仅诊断上界，不是全链成绩）。
- 例：`scored_0633` call 72 旧胜者 6 节点/price 6.037，存在 5 节点候选；call 78 同理
  （6→5）；call 90/131/143… 也是 1 步差。完整列表见 `diagnose-dev.json` 的 `events`。
- `size` 与 `schedule` 长度在尝试级候选上逐项相等（`fromzero/chain.py` 的 `Recorder`
  在 2 题上把 8+8+8+96+96+… 个候选逐个编译，`compiled == size`）；在本样本里没有
  观察到“节点数更少但排不进 48 个寄存器”的候选（`schedule` 不会重算，只会返回
  None）。所以“编译后步数”这个新打分在数值上就是候选图的节点数，但它的筛选过程
  把**中间值存活（按 last use 释放）、寄存器占用（48 槽无溢出）、重算成本（被丢弃候
  选不能靠重算救回）** 都交给现有调度器来判定，而不是旧的 price 罚分。

## 2. 最小原型：两阶段筛选

- Stage 1（不变）：沿用 V19 的 `consider` 打分、剪枝、随机数与尝试顺序；额外把每个
  `solve` 调用内见过的候选按节点数存下“同 size 的最低 price 代表”（影子 build 的
  `beam.hpp` 增加 `by_size` 与 `compiled_choice`，其它代码一字不改）。
- Stage 2：在 `Builder.run` / `Orchard.run` 里选完旧胜者后，只在**旧 price 不高于旧
  胜者 price** 的候选中，取节点数严格更小的那个（并列保留旧胜者）；随后照常接回
  V19 的全部 9 个阶段（构造阶段用同一批尝试，图优化阶段用同一个生产版 `walk`/
  `split`/`cascade`）。
- 因为只改选择、不改搜索，A/B 的构造预算（同样 attempts、同 seed、同参数）一致。
  B 额外做候选调度/回放比较，CPU 见 `cpu-measure.json`（另记）。
- 影子入口：`research/v22-roadmap/fromzero/chain.py::search_v19_compilechoice`；构建
  `compilebuild.py`；运行 `run.py`。

## 3. dev 24 结果（预先登记的小样本）

| | A = V19 | B = 编译步数两阶段 |
|---|---:|---:|
| 总步数 | 3487 | 3496 |
| 最长 | 231 | 229 |
| 对 A 的差值 | — | **A−B = −9（B 更差）** |

- 逐层：independent A 1513 → B 1520（−7）；bands 1359 → 1361（−2）；compact 615 → 615（0）。
- 逐题：B 严格短 1 题，严格长 6 题，17 题等长；见 `docs/reports/v22-fromzero/ledger.csv`。
- 合法性：两臂各 24/24 通过 `python src/verify.py` 与
  `node research/joint-search/replay.cjs`，两份 JSON 一致（`A-dev.*` / `B-dev.*`）。
- 冻结 gate（dev 需 `Σ(A−B) ≥ 4`、B 严格胜 ≥2、去最大胜题后 ≥1）**三项全失败**。
  结论：在本样本和本机制下，用节点数（编译步数）替换旧 price 排序**没有收益，反而
  略退**；不把 B 并入任何成绩指针。

## 4. holdout 100（dev 失败后按用户要求补跑，report-only 复核）

- A = V19：**12,475**；B = 编译步数两阶段：**12,485**；**A−B = −10（B 更差）**。
- 逐题：B 严格短 11 题、严格长 10 题、79 平（`docs/reports/v22-fromzero/ledger.csv`）。
- 两臂 100/100 通过 `src/verify.py` 与 `node research/joint-search/replay.cjs`，两份
  JSON 一致（`A-holdout.*`、`B-holdout.*`）。
- dev + holdout 合计 124 题：A 15,962，B 15,981，**A−B = −19**。
- 结论：dev、holdout 同号（B 略差）；本机制在 124 题固定样本上没有收益。

## 5. 接同一优化器后的结果

在两条从零线上接**同一个** v21.6 优化器：`--cpu --multi-temp --threads 1 --time 3
--seed 20261228`（与②③同 seed、同 3 CPU 秒/题），随后逐题比较。

| stage | 从零 A | 从零 B | A 接 v21 | B 接 v21 | 接后 A−B | 胜/负/平 |
|---|---:|---:|---:|---:|---:|---|
| dev 24 | 3487 | 3496 | 3462 | 3447 | **+15** | 12/6/6 |
| holdout 100 | 12475 | 12485 | 12333 | 12326 | **+7** | 29/22/49 |
| 合计 124 | 15962 | 15981 | 15795 | 15773 | **+22** | 41/28/55 |

- 四条接后 CSV 均通过 `src/verify.py` + BigInt 双回放（`after-*/after-*.python.json`、
  `.bigint.json`，`validation=true`）。
- 解释：**裸分是负的**（B 构造更差），但接同一优化器后 B 反而领先 22 步（124 题）。
  这不是预注册的门槛结论：v21 的 `--cpu` 截止对运行噪声敏感（③ 的 uniform 3 s 在
  holdout 上找到 1 步，我们②的同一 A 这次 3 s 是 0 步，见 ③ 报告与②），单 seed
  单次结果不能当机制成立。只把它记为「接优化器后的方向性信号」，不并入成绩指针。
- 两条从零线接 3 s 优化器后仍远高于 131,535 基线（子集 12 万+ 对 11,958），所以它
  只能说明**从零候选的排序**有相互作用，不能直接改善当前最佳。

### 运行更正

第一次跑 `after_optimizer.py` 时，研究脚本误用了 `algorithms.common.replay(row, p)`
的签名去调用 `replay(q, p)`（应使用 `algorithms.cone_graph.replay(q, p)`），异常被
`except` 吞掉，所有 v21 改进被丢弃，得到「没有任何变化」的假结果。修复为
`cone_graph.replay` 后，用同一 seed/同预算重跑，上表是修复后的结果；旧结果未使用。

## 6. 说明与限制

- B 的 Stage 2 只在“price 不高于旧胜者”的候选里按节点数选，这个剪枝是轻量的；
  不排除更强的联合打分会有别的结论，但本轮不扫参、不改 gate。
- 222 个 inversions 是 dev raw 阶段的局部诊断，不是全链可兑现步数；全链是否受
  益必须看下面的整题 A/B。
- 没有修改 `src/`、默认版本、`submissions/latest.json`、main；没有提交 Kaggle。

## 复现

```sh
cd competitions/santa-2026
python3 research/v22-roadmap/fromzero/build.py       # 候选 dump 影子
python3 research/v22-roadmap/fromzero/compilebuild.py # 两阶段选择影子
python3 research/v22-roadmap/fromzero/diagnose.py   # 诊断 222/5406
python3 research/v22-roadmap/fromzero/run.py --cohort dev --jobs 8 \
  --out experiments/v22-roadmap/fromzero/B-dev.json \
  --csv experiments/v22-roadmap/fromzero/B-dev.csv
python3 src/verify.py research/v22-roadmap/dev_puzzles.csv \
  experiments/v22-roadmap/fromzero/B-dev.csv
node research/joint-search/replay.cjs research/v22-roadmap/dev_puzzles.csv \
  experiments/v22-roadmap/fromzero/B-dev.csv
```
