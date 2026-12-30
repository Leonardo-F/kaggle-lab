# v23-next variants：全归档 value-set 变体池与 v21.6 variants pass

日期：2026-12-24 · 分支 `research/santa-roadmap`（worktree，未 commit / 未 push）
工作目录：`competitions/santa-2026/`；未修改 `src/`、`main`、默认版本或 `submissions/latest.json`。

## 结论

- 扫描 **500 个归档 `id,program` CSV**（165.2 MB / 76,185 行，全部 replay 合法，0 错误），
  按 v21 `replayValueSet` 语义抽取「非 start 的不同输出值」并逐题去重，得到 8,972 个
  CSV value set；再并入旧 `history-variants.jsonl`（4,324 条 program，新增 2,559 个 set）
  得 11,531 个候选。按 `|values| <= base value-set cost + 8`（且 != base set）筛选后为
  **6,934 条 / 990 题 / 9,812,288 B**（`variants.jsonl`，sha256 `f38d354e…`）。
- 以 **131,503** 为输入、`--time 10 --seed 20261231 --threads 1 --cpu --multi-temp`
  跑 8 shard、每题 10 CPU s 的 `--variants-jsonl` pass：**131,503 → 131,467**
  （**−36**，31 题严格变短；0 非法；1000/1000 合法）。
- `src/verify.py` 与 `node research/joint-search/replay.cjs` 双回放 **1000/1000 一致**，
  最长 290 步，输出 sha256 `fcc719faf818b9b6ac283aacd69a36f652fbba071ca142a4807382cde78f75f7`。逐题 ledger 见
  `experiments/v23-next/variants/ledger.csv`。
- 这是研究候选，未并入主候选、未提交/未更新 `latest.json`；本报告只声明本地双回放。

## 1. 变体池构建

### 1.1 扫描范围与合法性

- 扫描 `experiments/**`、`docs/**`、`research/**` 下 header 含 `id,program` 的 CSV，
  排除 live v23 工作目录（`experiments/v23-next`、`research/v23-next`、`docs/reports/v23-next`）。
  命中 **500 个文件 / 165,225,413 B / 76,185 行**（逐文件 sha256、mtime、行数见
  `experiments/v23-next/variants/files_scanned.csv`）。
- 76,185 行全部 JSON 解析成功并逐条精确回放通过：0 parse error、0 replay error、
  0 unknown id，共 10,345,751 条指令。回放规则与 v21 `eval_op_exact` 完全一致
  （寄存器/初始化、`+ - * /` 非零与整除、`1..L` 范围、全部 targets 覆盖、长度 1..4096）。
- 补充来源（单列，不冒充 CSV 扫描）：`experiments/v18-src/variants/history-variants.jsonl`
  是旧 v21 第四轮 pass 用的自有程序池（4,324 条 `id,program`，非 CSV）。同样按
  value-set 语义回放；4,324 个 set 中 **2,559 个** 不在 CSV 池内（2,292 个通过筛选）。

### 1.2 value set 语义

- 对每个合法 program 重放：起始值先进入 `seen`；每条指令的输出若不在 `seen` 中，则按首次
  出现顺序追加；`values` 即这些**非 start 的不同输出值**（与 v21 `replayValueSet` 相同）。
- 去重 key 为 `tuple(sorted(values))`（set 语义）；保留该 set 首次出现时的顺序。
  同一 key 多次出现只留一条（记录最短 program 长度与首次源文件）。池中所有值都来自合法
  程序输出，天然在 `1..L` 内，且包含全部 targets。

### 1.3 筛选规则

1. 丢弃 value set 与当前 131,503 候选的 value set 完全相同的集合（1,000 条）。
2. 丢弃 `|values| > base_value_set_cost + 8` 的集合（3,597 条）。
   - `base_value_set_cost` 用 131,503 候选自身的 value-set 大小（该候选每个指令都产生新值，
     故等于 program 长度；合计 131,503）。
   - 选 +8：覆盖 v21 `close-lineage walk` 只用 `size <= best+4` 的候选（本池 4,107 条），
     同时保留 `|V|==base` 的 259 条等长但不同集合（225 题）与大量低 Jaccard 供体
     （`targetConeGraftMove` 优先 J<0.25/0.70）。
3. 每题 cap=24（按大小/多样性选）；**未触发**：筛选后单题最多 14 条，因此全部 6,934 条
   都保留（选择函数仅在候选 > cap 时裁剪）。均值 6.93 条/题（按 1000 题），中位 7。
4. 10 题在归档中没有非 base 的 value set，故 0 变体（`scored_0061, 0126, 0301, 0365,
   0485, 0490, 0537, 0676, 0721, 0798`），pass 对它们等同于纯 v21。

### 1.4 池统计

| 项目 | 数值 |
|---|---|
| CSV 去重 value set（1,000 题） | 8,972（min 1 / median 9 / mean 8.97 / max 17） |
| 并入旧 JSONL 新增 | 2,559 |
| union 候选 | 11,531（min 1 / median 12 / max 23） |
| 丢弃 = base set / > base+8 | 1,000 / 3,597 |
| **最终记录 / 题 / 文件** | **6,934 / 990 / 9,812,288 B** |
| 每题条数 | 1..14，中位 7，mean 6.93 |
| 相对 base 的 size 差 | 0: 259；+1: 1,072；+2: 961；+3: 962；+4: 853；+5: 783；+6: 720；+7: 689；+8: 635 |
| 与 base set 的 Jaccard | <0.25: 1,903；0.25–0.70: 4,350；0.70–0.90: 663；0.90–0.98: 18 |
| ≤ base+4（close-lineage 可用） | 4,107 |

## 2. pass 设置与运行

- 输入：`experiments/v22-roadmap/merged-v22-best-131503.csv`（131,503；sha256 `4f26d154…`）。
  启动时（02:09:41）`experiments/v23-next/lead/pass1/summary.json` 不存在，故按要求未用
  lead 的中间候选；本 pass 从 131,503 独立出发。
- 命令（每 shard 125 题，8 个 shard 轮转切分，`--ids-file` 各 125 行）：
  ```
  DYLD_LIBRARY_PATH=experiments/v21-tools LD_LIBRARY_PATH=experiments/v21-tools OMP_NUM_THREADS=1 \
  experiments/v21-tools/v21_triwalk_pro --puzzles data/puzzles.csv \
    --in-csv experiments/v22-roadmap/merged-v22-best-131503.csv \
    --ids-file experiments/v23-next/variants/shards/ids-XX.txt \
    --out-csv experiments/v23-next/variants/shards/out-XX.csv \
    --time 10 --seed 20261231 --threads 1 --cpu --multi-temp \
    --variants-jsonl experiments/v23-next/variants/variants.jsonl
  ```
- 接收规则：逐题只在候选**严格更短且 replay 合法**（v21 自身 + Python 精确回放双重检查）时
  替换输入；同题多 shard 取最短。→ `invalid_candidates=0`、`seen=1000`、`missing=[]`。
- CPU/墙钟：子进程 CPU 合计 **10,004.4 s**；wall **6,231.7 s**（含以下共享机器协调暂停，
  不是纯净计时）。按 10 CPU s × 1000 题预算 ≈ 10,000 CPU s，实测略高为 v21 启动/收尾开销。
- 并发/暂停时间线（`experiments/v23-next/variants/pause.log`、`gate.log`）：
  - 02:09:41 启动，lead pass 尚在跑 → gate 只放行 4 个 shard（各 125 题）。
  - 02:15:43 机器 loadavg 异常（外部 rusage 误判）→ 按 lead 要求 SIGSTOP 我的 runner+4 子进程。
  - 03:05:17 按 lead 通知 SIGCONT 原 4 个；gate 2400s 超时同时放行另 4 个，随即对新增 4 个
    再 SIGSTOP，保持「summary 前 4 并行」。
  - 03:32:18 lead `summary.json` 出现（lead 03:00 起的 8×25-id chunked pass：131,503→131,468，
    −35 / 31 题）→ SIGCONT 其余 4 个 → 8 并行。
  - 03:53:38 末 4 个 shard 完成；runner 自动 merge + 双回放 + ledger，03:53:40 写出 summary。
  - 说明：暂停期间 v21 用 `CLOCK_PROCESS_CPUTIME_ID`（`--cpu`），不消耗 CPU 预算；
    墙钟时间包含暂停。

## 3. 结果与验证

- 总分 **131,503 → 131,467**（**−36**），**31** 题严格变短
  （`out.csv`，sha256 `fcc719faf818b9b6ac283aacd69a36f652fbba071ca142a4807382cde78f75f7`，最长 290 步）。
- 双回放：
  - `python src/verify.py data/puzzles.csv experiments/v23-next/variants/out.csv --report experiments/v23-next/variants/verify.python.json`
    → `puzzles=1000, validated=1000, score=131467, max_steps=290`。
  - `node research/joint-search/replay.cjs data/puzzles.csv experiments/v23-next/variants/out.csv > experiments/v23-next/variants/replay.bigint.json`
    → 同上并 `submission_sha256` 一致，`agree=true`。
  - `ledger.csv` 逐题记录 input_len / candidate_len / out_len / delta / improved / 来源 shard /
    replay_quick / replay_python / replay_bigint；`pass_stats.json` 是汇总。
- 逐题收益分布（`delta` 题数）：−1: 29 题；−2: 1 题（scored_0504, 172→170）；
  −5: 1 题（scored_0275, 145→140）；单题最大 −5。
- 分 shard 贡献（`shard_stats.json`，来自 8 个 v21 日志的 SUMMARY 行与 `xov=`/`gr=` 计数）：

  | shard | n | start | best | saved | wins | xov | gr(acc) | gr(w) |
  |---|---|---|---|---|---|---|---|---|
  | 0 | 125 | 15,544 | 15,534 | 10 | 10 | 511 | 199 | 0 |
  | 1 | 125 | 17,221 | 17,218 | 3 | 3 | 498 | 245 | 0 |
  | 2 | 125 | 16,128 | 16,121 | 7 | 3 | 816 | 631 | 0 |
  | 3 | 125 | 16,034 | 16,033 | 1 | 1 | 1,309 | 1,142 | 0 |
  | 4 | 125 | 16,033 | 16,030 | 3 | 3 | 833 | 293 | 0 |
  | 5 | 125 | 16,620 | 16,616 | 4 | 4 | 658 | 259 | 0 |
  | 6 | 125 | 16,660 | 16,658 | 2 | 2 | 600 | 221 | 0 |
  | 7 | 125 | 17,263 | 17,257 | 6 | 5 | 1,324 | 1,028 | 0 |
  | **合计** | **1,000** | **131,503** | **131,467** | **36** | **31** | **6,549** | **4,018** | **0** |

- **变体被实际消费的证据**：8/8 个 shard 的逐题日志都有 `xov>0`；合计 `xov=6,549`
  = `crossoverMove` 尝试次数，`gr=4,018` = `stConeGraftAcc`（cone-graft 被接受的状态移动），
  `w=0` = `stConeGraftWin`（其中刷新 best 的次数）。`stXoverWin` 不在日志中，故 31 个 win
  中多少直接来自 variants 移动无法归因；`w=0` 仅说明 cone-graft 分支没有直接刷新 best。
- **与同期 lead pass1 的只读对照**：lead 的 seed 20261229、无 variants、同 131,503 输入
  → 131,468（−35 / 31 题）。两者各 31 个改善题，交集 12（其中 11 题同长；scored_0275
  我 140 vs lead 143，我短 3），我独有 19 题、lead 独有 19 题；逐题取短为 **131,445**
  （−58）。这只是只读比较，本任务没有写任何合并文件（合并在 lead 侧）。
- 注意：本轮与旧 v21 第四轮 variants pass（131,686→131,642，−44/41 题，seed 20261224，池
  4,324 条，约 30 min wall）**输入、seed、池、机器负载都不同**，只能并列参考，不能把差值
  归因于池子扩大；本 pass 未做「同 seed/tie 无 variants」对照，不作因果声明。

## 4. 限制

- 池只来自本仓库自己的历史合法程序（CSV 存档 + 旧 variants JSONL），无公开/他方程序，
  也未合成新 value set；10 题没有可用非 base set。
- value set 含程序里出现过但最终未用于 target 的值（v21 语义如此）；去重按 set（顺序只保留
  首次出现），不代表程序语义等价。
- 变体仅是「起始值集」；最终是否更短由 v21 的 10 CPU s 搜索决定；单 seed、无重复/无对照，
  收益随机性未量化。
- 共享机器上多 agent 抢 CPU，墙钟含 SIGSTOP 与争用，不能作为吞吐/成本比较；`--cpu` 的
  CPU 累计才是可比量。
- 验证范围仅为本地 `src/verify.py` 与离线 simulator 的 BigInt 回放（1000/1000），
  不是 Kaggle 榜单分数，也不是正式提交；未改 `submissions/latest.json`。
- 未把结果并入任何 `merged-v23` 主候选；由 lead 决定是否合并。未 commit / 未 push。
- `ledger.csv` 的 `replay_bigint` 列由 `replay.cjs` 的聚合断言（validated=1000 且失败即退出）
  给出；脚本不逐题打印，故以聚合 1000/1000 为准，不单独给每题 JS 布尔。

## 5. 复现

```bash
cd competitions/santa-2026
# 1) 建池（约 35 s；读 500 CSV + 旧 JSONL）
python3 research/v23-next/variants/build_pool.py \
  --base experiments/v22-roadmap/merged-v22-best-131503.csv \
  --margin 8 --cap 24 --close-slots 12 --close-margin 4
# 2) 跑 8 shard variants pass（约 10,000 CPU s；自动 gate、写 out.csv/summary/ledger + 双回放）
python3 research/v23-next/variants/run_variants_pass.py \
  --input experiments/v22-roadmap/merged-v22-best-131503.csv \
  --variants-jsonl experiments/v23-next/variants/variants.jsonl \
  --time 10 --seed 20261231 --shards 8
# 3) 汇总
python3 research/v23-next/variants/summarize_pass.py
```

## 6. 产物

| 文件 | 说明 |
|---|---|
| `experiments/v23-next/variants/variants.jsonl` | 6,934 条 `{id,values}` 变体池（9.8 MB） |
| `experiments/v23-next/variants/pool_manifest.json` | 扫描/筛选/池计数/sha256 |
| `experiments/v23-next/variants/pool_raw_stats.json` | 过滤前统计 |
| `experiments/v23-next/variants/pool_kept_stats.json` | 过滤后统计（含 0 变体题列表） |
| `experiments/v23-next/variants/pool_per_puzzle.csv` | 逐题 base_cost / 候选 / 保留 |
| `experiments/v23-next/variants/files_scanned.csv` | 500 个扫描文件 manifest |
| `experiments/v23-next/variants/out.csv` | pass 输出（1000 题） |
| `experiments/v23-next/variants/summary.json` | 输入/参数/CPU/wall/验证/分片 |
| `experiments/v23-next/variants/pass_stats.json` | 收益分布、top、分片表 |
| `experiments/v23-next/variants/ledger.csv` | **逐题 ledger**（1000 行） |
| `experiments/v23-next/variants/verify.python.json` | `src/verify.py` 报告 |
| `experiments/v23-next/variants/replay.bigint.json` | `replay.cjs` BigInt 报告 |
| `experiments/v23-next/variants/shards/` | 每 shard 的 ids/log/out |
| `experiments/v23-next/variants/gate.log`, `pause.log` | 并发 gate 与暂停/恢复时间线 |
| `research/v23-next/variants/build_pool.py` | 建池脚本 |
| `research/v23-next/variants/run_variants_pass.py` | 跑 pass + 合并 + 双回放 + ledger 脚本 |
| `research/v23-next/variants/summarize_pass.py` | 汇总脚本 |

未 commit / 未 push；未改 `src/`、`main`、默认版本、`submissions/latest.json`。
