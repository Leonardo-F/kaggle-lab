# v21.6 寄存器压力 A/B：开发集未通过，停止

2026-12-22，`research/santa-roadmap`，基线提交 `b1f4368`。本轮检验的唯一问题是：v21.6
源码中默认关闭的 **两阶段寄存器放松**（`--two-stage-frac 0.45 --relax-regs 96`）能否在相同
10 CPU 秒/题下，比当前默认 v21.6 在“长题 + 满 48 寄存器”的 H 程序上多省步数。

**结论：开发集只差 2 步、只有 1 道胜题，未通过冻结门槛。按协议不运行复核集，不扩千题，
不把本机制写成有效。** `scored_0334` 的 B 程序 207→205 是合法观察，保留作研究候选，不据此
宣称机制成立。

## 冻结与范围

- 输入：`submissions/joint-best-per-puzzle-score-131590.csv`，SHA-256
  `1c1a7f3b0670e26ebb062f2a664d2a9ee6a56ea6d75d944d4d8b82ff5afad4c5`，总分 131,590。
- 官方题面 SHA-256：`b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`。
- 冻结文件：[`research/v21-regpressure/freeze.json`](../../../research/v21-regpressure/freeze.json)
  SHA-256 `6e376e3bc396bcd6ff20c5f2dede89ad043d6ca5498fd93fee5b2690a2681865`。
  生成脚本 [`freeze.py`](../../../research/v21-regpressure/freeze.py)，检索与运行命令见下。
- 候选池：H 程序长度 ≥ 200 且 `peak_live == 48` 的 independent / bands 题，共 153 道
  （independent 122、bands 31）。`peak_live` 按 `freeze.py` 中「定义后仍会被读取的活跃写
  值」逐指令统计；该诊断只用于选题，计分一律用合法指令数。
- 分层后按 `sha256("santa-v21-regpressure-v1|" + id)` 升序：前 16 independent + 前 8 bands
  为 dev（24 题），接下来 16 + 8 为 check（24 题，未运行）。
- **没有真正的未使用题池**：1,000 题此前都参加过 v21 的全量 pass。这是冻结的等预算机制
  A/B，不是对新题泛化的验证。故意没有按对 SFT / 公开前沿的差距挑题。

## 两臂

两臂只在 v21 额外开关上不同，使用相同 24 道题、相同输入、相同 seed，8 个分片并发，
v21 单线程、`--cpu`、每臂每题 10 CPU 秒。程序从官方题面与 H 重放，只接受严格更短且回放
合法的候选。

```sh
# A: v21.6 默认
v21_triwalk_pro --puzzles subset_puzzles.csv --in-csv subset_input.csv \
  --ids-file <shard>.txt --out-csv out.csv --time 10 --seed 20261226 \
  --threads 1 --cpu --multi-temp
# B: 相同命令，追加
  --two-stage-frac 0.45 --relax-regs 96
```

运行脚本：[`research/v21-regpressure/run.py`](../../../research/v21-regpressure/run.py)。

## 开发集结果

| 指标 | A（默认） | B（two-stage） |
| --- | ---: | ---: |
| 24 题总分 | 5439 | 5437 |
| 相对 H 节省 | 0 | 2 |
| 严格胜 / 平 / 负 | — | 1 / 23 / 0 |
| 总 CPU 秒 | 244.27 | 240.14 |

- 唯一胜题：`scored_0334`，H 207、A 207、B 205（A−B=2；最大单题收益也是 2）。
- 减去最大胜题后的净省：0；所需 ≥1。整批净省 2，所需 ≥6；胜题 1，所需 ≥3。**三项均失败。**
- CPU 比 B/A = 0.983；两臂均 24/24 通过 `src/verify.py` 与 BigInt 两次回放，无非法候选，
  24 个 ID 的输出覆盖完整（A 与 B 各读到 24 个 ID）。
- 复核集没有运行：按冻结协议只有 dev 通过才解锁 check。千题、`--soft-reg-max` 等其他
  开关、生产 `src/`、`submissions/latest.json` 均未改动。
- 开发集里 A 本身对 H 省 0 步，说明这个“长题 + 满寄存器”的 10 秒样本几乎没有收益；不能
  由此推断其他题或更长时间预算没有收益。

一次性合法的旁支：用 B 在 `scored_0334` 的两步改善替换 H 的相应行，得到千题研究候选
**131,588**，Python 与 BigInt 双回放 1000/1000、最长 290，SHA-256
`940472643dd25990f0f29e5191979e9a4ac9a49661cedfc99b5794fe2e936dbe`
（见 `experiments/v21-regpressure/candidate-131588.csv`，不提交 Git）。这不代表 A/B 门槛通过。

## 报告更正

最初写入 `dev.json` 的 `no_missing_shard_outputs` 为 false：当时只在 `got` 中记录**严格变短**
的候选，把未改善的题误算成没有输出。核对每个分片 out CSV 后，A、B 都覆盖 24/24 个 ID。
保留原始记录 [dev.initial.json](dev.initial.json)，更正在 [dev.json](dev.json) 的 `coverage`
与 `correction` 字段；整批净省、胜题数、去最大胜题净省都没有改变，门槛仍不通过。

## 复现与产物

```sh
cd competitions/santa-2026
python research/v21-regpressure/freeze.py        # 新建目录才可重建
python research/v21-regpressure/run.py dev      # 冻结后只跑一次
python src/verify.py experiments/v21-regpressure/dev/subset_puzzles.csv \
  experiments/v21-regpressure/dev/B.csv
node research/joint-search/replay.cjs experiments/v21-regpressure/dev/subset_puzzles.csv \
  experiments/v21-regpressure/dev/B.csv
```

- 机器可读：[dev.json](dev.json)、[dev.initial.json](dev.initial.json)。
- 输出与日志：`experiments/v21-regpressure/dev/`（不是 Git 证据；其 A/B CSV 哈希见 dev.json）。
- B 候选 CSV SHA-256：`6ae622bec5da06c5ef232ac8ff499563a8e3a812e519ccdee2815fee81276b10`；
  A CSV SHA-256：`10f6426bd4c87650a44bdc895d8ef6a1433343ef92ce02266680d7b5ac62e103`。
- 双回放：`experiments/v21-regpressure/dev.json` 的 `validation`；题面与输入 SHA 的再次核对见
  `experiments/v21-regpressure/dev/started.json`。
- 复现环境：macOS arm64，Apple clang 21，Python 3.13.2，Node v20.17.0；
  v21 二进制来自本机 `research/v21/build.py`，与云端实验不是同一二进制，不能要求逐题轨迹相同。
