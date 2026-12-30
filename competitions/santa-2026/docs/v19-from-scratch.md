# V19：把 137,031 的从零阶段链接入 `src`（`--version v19`）

状态：**已接入 `src` 并通过千题认证：`--version v19` 1,000/1,000 = 137,031，输出与研究链逐字节相同（SHA-256 `4bd4c2ce…b0621`）。**

2026-12-20 的从零研究链把 `--version v18` 的 145,865 压到 **137,031**（比历史从零父解
F0=137,137 低 106），证据见 [V18 从零接入](v18-from-scratch.md) 与
[from-scratch-chain.json](reports/v18-from-scratch/from-scratch-chain.json)。这些阶段此前只在
`research/joint-search` 的工具和 `experiments/v18-src/` 的 CSV 里；本页记录把同一阶段链做成
生产 CLI 的显式版本 `--version v19` 的接入。

## 阶段链（冻结配置）

所有阶段只读官方题面：构造器接收空图（与 `run.py --exe ...` 不带 `--input` 相同），
图优化器接收当前最优程序的 `value graph`。每个候选都经 `cone_graph.schedule` + 回放，
**只有严格更短才替换**（等长保留先项，与 `run.py` / `choose_stages.py` 一致）。

| 阶段 | 工具 | seed | 参数 | 题域 | 千题贡献 |
| --- | --- | ---: | --- | --- | ---: |
| v18 raw + shared hub | refine/bands/ladder + bloom | — | 见 [raw_v18.py](../src/algorithms/raw_v18.py) | 1,000 | 145,865 |
| ladder44 | `ladder` | 878758 | `44 9 1 44 0.57 31` | structured 758 | −5,327 |
| product36 | `latent` | 681713 | `36 12 1 44 0.60` | structured 758 | −198 |
| free96 | `cold` | 923471 | `96 16 1 30 6 0.67` | independent 242 | −392 |
| bands88 | `bands` | 524944 | `88 12 1 38 0.65 31 38` | bands 211 | −414 |
| fwalk | `walk` | 334598 | `1260 1700 1 6 10 8500 129` | 1,000 | −1,666 |
| fsplit | `split` | 871730 | `2 10 23 0` | 1,000 | −340 |
| rich96 | `refine` | 84974 | `96 16 1 28 0.69 31 48` | independent 242 | −109 |
| split2 | `split` | 973611 | `2 14 31 48` | 1,000 | −85 |
| cascade | `cascade` | 41118 | `720 155 8 3 1 10 8000 115` | 1,000 | −303 |

`structured` = `raw_v18.stratum` 的 bands + compact（初值最大 ≤ 40，共 758 题）；`bands` / `independent`
沿用同一分层定义。最后两个算子 split2 与 cascade 都从 rich96 状态独立运行，取
`min(rich96, split2, cascade)`（并列保留前者），与
[choose_stages.py](../research/v18-p1/choose_stages.py) 的合并顺序一致。

## 实现

- [src/algorithms/staged_v19.py](../src/algorithms/staged_v19.py)：`STAGES` / `FINAL_STAGES`
  冻结表、题域筛选、`_invoke`（子种子 = `seed + sha256(json(id))[:8]`，与 `run.py` 相同）、
  `search_v19`。`solver.py` 新增 `STAGED_VERSION="v19"` 与路由 `{"staged": search_v19}`。
- `src/algorithms/native/` 补齐 `cold.cpp`、`split.cpp`、`cascade.cpp`、`cascade.hpp`、
  `walk.cpp`、`latent.cpp`（其余头文件原已存在，逐字节与 research 相同）；
  `native/build.py` 增加 `cold/split/cascade/walk/latent` 五个 kernel（KERNELS 19→24）、
  `cascade.hpp`/`ladder.hpp` 进入源码指纹，并为每个新 kernel 加冒烟输入。
- `tests/test_solver.py`：KERNELS 计数 24、v19 路由与 3 题域筛选单测、`test_v19_staged_route`
  在 tiny 题上真实调用（3 步）。`tests/test_reconnect.py` 的源码指纹清单保持。

## 等价核对（已做）

对六个覆盖三层的题各跑 `search_v19`：`scored_0001`(independent) 239、`scored_0002`(independent)
255、`scored_0003`(bands) 197、`scored_0006`(compact) 110、`scored_0007`(compact) 136、
`scored_0012`(bands) 178——**长度与程序逐字节都等于研究链的
`fromscratch-...-split2-cascade.csv`**。另用 5 道最短题走完整 CLI
（`--version v19 --checkpoint ...`），5/5 合法、11 步，3.7 秒。

## 千题认证（完成）

```sh
python src/algorithms/native/build.py
python src/graph_solver.py data/puzzles.csv --version v19 --jobs 8 \
  --checkpoint experiments/v19-full/v19.sqlite \
  --output experiments/v19-full/v19.csv
python src/verify.py data/puzzles.csv experiments/v19-full/v19.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v19-full/v19.csv
```

2026-12-21 00:35，`--version v19` 千题运行完成（此前 checkpoint 137/1000，11:39 后用 `--resume`、8 jobs 续跑剩余 863 行）：

- **137,031 步、最长 295、1,000/1,000 合法**；`src/verify.py` 与 BigInt 回放一致。
- 输出 SHA-256 `4bd4c2cec21b7a03b276fe757d383d88cd73efa8925c663eb0fc4c87d52b0621`，与研究链 `fromscratch-...-split2-cascade.csv` **逐字节相同**。
- 证据：[summary.json](reports/v19-from-scratch/summary.json)、[python](reports/v19-from-scratch/validation/v19.python.json)、[bigint](reports/v19-from-scratch/validation/v19.bigint.json)；运行目录 `experiments/v19-full/`（本地、git-ignored）。

## 与 V17 `v17-f` 的关系

`v19` 是**从零构造 + 图改写阶段链**，不是优化器；要复现“先新从零、再 V17 F 续跑”，在同一条
命令之后显式调用已接入的冻结优化策略即可：

```sh
python src/graph_solver.py data/puzzles.csv --mode optimize --strategy v17-f \
  --baseline experiments/v19-full/v19.csv --jobs 8 --output experiments/v19-full/v19-v17f.csv
```

`v17-f` 见 [v17f-src-continuation.md](v17f-src-continuation.md)。默认 `SOLVER_VERSION` 仍为 v12，
`latest.json` 当时不改；2026-12-20 晚已由 V18 归档 131,590 指向（见 [v18.json](reports/v18.json)）。
