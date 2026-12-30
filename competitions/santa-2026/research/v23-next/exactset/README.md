# v23-next exactset

探索性原型：从 131,503 研究候选的 value set S 出发，在受限 universe 内用 MILP
（`scipy.optimize.milp` / HiGHS）求精确的最小闭合值集。

**结论（负结果）**：5 道 dev 题上 core（U=S）与 pool（U=S ∪ top-12 一步候选）的 MILP
最优都等于 |S|；没有找到严格更短程序。完整模型、邻域、时间、限制见
[报告](../../../docs/reports/v23-next/exactset.md)。

## 入口

- `exact_proto.py`：MILP 模型（x_v / z_d / ℓ_v）+ 邻域定义 + 抽取（`cone_graph.schedule`）
  + 自检。`--self-test` 跑 2 个 4→2 的合成小题，证明存在改进时能找出并回放。
- `pool_k_probe.py`：`scored_0515` 的 K=16/24/32 规模/时间探测。

## 复现（在 `competitions/santa-2026/` 下）

```bash
python research/v23-next/exactset/exact_proto.py --self-test \
  --out experiments/v23-next/exactset/self-test.json
python research/v23-next/exactset/exact_proto.py \
  --ids scored_0887,scored_0515,scored_0065,scored_0989,scored_0723 \
  --stage core,pool --pool-size 12 --time-limit 90 \
  --out experiments/v23-next/exactset/proto-results.json
python research/v23-next/exactset/pool_k_probe.py --id scored_0515 \
  --ks 16,24,32 --time-limit 120 \
  --out experiments/v23-next/exactset/pool-k-probe-0515.json
python src/verify.py experiments/v23-next/exactset/dev5-puzzles.csv \
  experiments/v23-next/exactset/dev5-baseline.csv
node research/joint-search/replay.cjs experiments/v23-next/exactset/dev5-puzzles.csv \
  experiments/v23-next/exactset/dev5-baseline.csv
```

结果 JSON / CSV 在 `experiments/v23-next/exactset/`（git-ignored）。
