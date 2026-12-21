# v21.6 value-set annealer：对现有 CSV 的新优化器（2026-12-20）

状态：**五轮千题 10 秒 pass（第四轮带自有 variants）+ top-200 30 秒完成：当前候选 **131,590**（自 H 132,487 起 −897）。**

## 为什么用它

H=132,487 上，之前的本地算子已几乎饱和：V17 R08 的 walk/split/cascade、r22/reconnect 新种子、Rudolph polish、CP-SAT 单题重组等都只有 0–3 步或 0 收益（[公开方案笔记](public-solution-notes.md)、[V18 探针](reports/v18-p1/post-full-probes.md)）。公开的 **v21.6 triwalk_pro** 是值集合退火器，和 `walk` 不同：它有 ±6 cost-0 anchor windows、overshoot division lift、SLACK 排序、Depth-3 MITM、目标锥嫁接等新移动；在 12 道随机 H 题、10 秒/题、`--multi-temp` 下实测：

- 改善 **3/12** 题，合计 **1,193 → 1,189（−4）**；三条改善分别 −1/−2/−1。
- 输出经 `src/verify.py` 12/12 合法回放（独立于 v21 自身校验）。
- 这是一个小样本探针，说明它能在 H 上找到之前本地算子找不到的合法改进。

## 首轮完整千题 pass（已通过）

- 输入：H + 新从零 R14 的逐题最佳 **132,174**（141 题省 313）。
- 参数：`--time 10 --seed 20261220 --shards 8 --jobs 8 --temp-mode multi`。
- 输出：**132,032**，**109 题严格缩短、共省 142 步**；不合法候选 0，缺失 0。
- Python `src/verify.py` + BigInt 回放均 1,000/1,000 合法，输出 SHA-256
  `c0a223d8eec1e830f5f249f95a312f783ad583304974369687cbe49de274f7b0`，最长 291。
- 相对原 H=132,487 已低 **455 步**；证据 [pass1-summary.json](reports/v21/pass1-summary.json) 与 `reports/v21/validation/pass1.*.json`。
- 这是“新从零候选逐题择优 + v21 优化器”的**混合候选**，不是纯从零分数。后续 R17…R27 与 v21 pass2–5 / top-200 / variants 继续融合后最终到 **131,590**；2026-12-20 晚已提升为 V18 当前最佳归档（[`submissions/joint-best-per-puzzle-score-131590.csv`](../submissions/joint-best-per-puzzle-score-131590.csv)，`submissions/latest.json` → [v18.json](reports/v18.json)）。

## 第二轮 v21 pass（seed 20261221）

- 输入：H + R14 + R17 + pass1 的逐题最佳 **131,978**。
- 同样 10 秒/题、8 分片、`--multi-temp`；输出 **131,865**（−113，90 题；0 非法/缺失）。
- Python+BigInt 1,000/1,000 双回放一致，SHA-256 `77bfcaaf…`（见 [pass2-summary.json](reports/v21/pass2-summary.json)）。
- 两轮 v21 共省 142+113=255 步；加上 R14/R17 与 H 的逐题择短，当前混合候选 **131,865**（比原 H 132,487 低 622）。

## 来源、许可与边界

- 唯一来源：Kaggle 公开数据集 [v21.6 Frontier 126756 & CPU/GPU Solvers](https://www.kaggle.com/datasets/vibekaggler/santa-2026-v216-frontier-126756) 的 `v21_triwalk_pro.cpp`、`reg_compiler.cpp`（Apache-2.0，作者 `vibekaggler`/Catalyst；文件头保留 upstream credits）。
- 文件原样放在 [research/v21/](../research/v21/)，SHA-256 与来源见 [NOTICE.md](../research/v21/NOTICE.md)。
- **没有读取、复制或合并任何公开前沿程序 CSV**（包括 v21_126756.csv、Hillside frontier 等）；输入只是我们自己的 H、新从零候选或它们的逐题择短结果。公开前沿只用于差距对照。
- 它不是 `src` 生产求解器的依赖；目前是 `research/v21` 的可复现优化器驱动。若后续全量收益通过并稳定，可再评估是否作为显式策略接入。

## 复现

```sh
cd competitions/santa-2026
python research/v21/build.py
python research/v21/run.py data/puzzles.csv \
  experiments/v18-src/v17f/merged-H-r14.csv \
  experiments/v18-src/v17f/merged-H-r14-v21-10s.csv \
  --time 10 --seed 20261220 --shards 8 --jobs 8 \
  --report experiments/v18-src/v17f/merged-H-r14-v21-10s.json
python src/verify.py data/puzzles.csv experiments/v18-src/v17f/merged-H-r14-v21-10s.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v18-src/v17f/merged-H-r14-v21-10s.csv
```

本机 macOS 没有 OpenMP，`build.py` 不带 `-fopenmp` 编译，v21 以单线程运行；驱动按题号切 8 个 shard 并发运行（每 shard 单线程），总时间约 `time × ceil(1000/8)`。驱动只接受严格更短且回放合法的候选，输出后再由独立 verifier 与 BigInt 回放验证。

## 与 V17 `v17-f` 的关系

- `v17-f` 是 V17 独立 F 序列的冻结 `reconnect` 多轮策略（见 [V17-F 接入](v17f-src-continuation.md)）。
- v21 是**外部开源**值集合退火优化器，作用于显式输入 CSV（如 H+新从零逐题最佳）。它可以作为 H 的进一步优化 pass，而不是从零构造器。
- 当前验证中：H + R14 逐题最佳为 **132,174**（141 题省 313，Python 回放通过）；以此作为 v21 10 秒 pass 的输入。R17…R27 的 V17 F 续跑与 v21 余下 pass 仍待运行。


## 第三轮 v21 pass（seed 20261222）

- 输入：H + R27 + 前两轮 v21 的逐题最佳 **131,801**。
- 10 秒/题、8 分片、`--multi-temp`；输出 **131,721**（−80，73 题；0 非法/缺失）。
- Python+BigInt 1,000/1,000 双回放一致，SHA-256 `bb0645f0…`；见 [pass3-summary.json](reports/v21/pass3-summary.json)。
- 三轮 v21 共省 142+113+80=335 步；当前混合候选 **131,721**，比原 H=132,487 低 766。仍未达到 130,000。


## 定向补齐：top-200 缺口题 30 秒 pass

对当前 131,721 与公开 v21 126,756 的长度差最大的 200 题，再跑 v21 `--time 30 --seed 20261223`、8 分片：

- 子集 200 题：42,151 → 42,116（**23 题、35 步**）；0 非法/缺失。
- 合并回全量：**131,686**（1,000/1,000 Python+BigInt 一致，SHA-256 `a1035b87…`，最长 290）。
- 自原 H 132,487 起，v21 三轮 + 定向一轮与 R14…R27 融合后共低 **801 步**；仍高于 130,000。
- 证据：[top200-summary.json](reports/v21/top200-summary.json)、`reports/v21/validation/top200-pass.*.json`、[top200-report.json](reports/v21/top200-report.json)。


## 第四轮 pass（带自有历史 variants）

- 输入 131,686；`--time 10 --seed 20261224 --shards 8 --variants-jsonl experiments/v18-src/variants/history-variants.jsonl`（4,324 条自有联合研究程序的 value-set 变体，无公开程序）。
- 输出 **131,642**（−44，41 题；0 非法/缺失），Python+BigInt 1,000/1,000 一致，SHA-256 `6cba51c7…`。
- 相比不带 variants 的 pass 收益更小（耗时也更长，约 30 分钟）；保留为证据，不把 variants 当成主要收益来源。
- 证据：[pass4-summary.json](reports/v21/pass4-summary.json)、[pass4-report.json](reports/v21/pass4-report.json)。


## 第五轮 pass（无 variants）

- 输入 131,642；`--time 10 --seed 20261225 --shards 8`；输出 **131,590**（−52，45 题；0 非法/缺失），Python+BigInt 一致，SHA-256 `1c1a7f3b…`。
- 证据：[pass5-summary.json](reports/v21/pass5-summary.json)、[pass5-report.json](reports/v21/pass5-report.json)。
- 当前混合候选 131,590；距离 130,000 还差 1,590。v21 单轮边际收益已从 142 → 113 → 80 → 44 → 52，趋于收敛。


## 第六轮 pass（seed 20261227，4 分片本地）

- 输入 131,590；`--time 10 --seed 20261227 --shards 4 --jobs 4`；输出 **131,553**（−37，30 题；0 非法/缺失）。
- Python 与 BigInt 1,000/1,000 一致，最长 290，输出 SHA-256 `aae0a5fa1ad2dbc510e8d22302cd3dd29c3b91db38a99f3fca78a6a1de8b040f`。
- 证据：[pass6-summary.json](reports/v21/pass6-summary.json)、[pass6-report.json](reports/v21/pass6-report.json)。
- 本轮仍在 `--multi-temp` 默认路径、无 variants。用新 seed、4 分片在 macOS arm64 上运行；与之前 8 分片云端不是逐题轨迹比较，只把逐题严格更短的合法输出并入候选。
- 同轮还测试了默认关闭的 `--two-stage-frac 0.45 --relax-regs 96`：冻结的 24 题 dev 只有 1 题 −2 步，未过门槛；没有扩样。见 [v21-regpressure 报告](reports/v21-regpressure/report.md)。
- 全局候选在叠加本轮和两个已停机制产生的合法单题改善后为 **131,539**（仍为研究候选，未改 latest.json）。
