# Santa 2026 V17 · 最终方案（研究归档）

当前生产接入使用 [Santa README](../../README.md) 的 `--mode optimize --strategy reconnect-multi`。本目录与 joint-search 原始代码仅供历史复现，不是 CLI 运行依赖。

当前唯一维护的 **1,000 题逐题最优** 归档：

| 路线 | 文件 | 分数 | 最长 | SHA-256 |
| --- | --- | ---: | ---: | --- |
| 逐题最优（等于 V17 H） | [`submissions/joint-best-per-puzzle-score-132487.csv`](../../submissions/joint-best-per-puzzle-score-132487.csv) | **132,487** | 293 | `2b276c52…426fc9` |

2026-12-20 的逐题比较（10 份完整 CSV、1,000 题）确认：V17 历史融合线 H 的 132,487 在每一题都不劣于其他所有旧 CSV，按题取最短后仍是 H 本身，因此复制改名为现在唯一维护的提交归档，并让 `submissions/latest.json` 指向它（[V17 正式报告](../../docs/reports/v17.json)）。逐文件比较见 [`docs/submissions-best-2026-12-20.md`](../../docs/submissions-best-2026-12-20.md)。

完整方案、R01–R53 全部尝试与失败记录见
[`docs/v17-2026-12-19.md`](../../docs/v17-2026-12-19.md)。

## 本目录保留的东西

| 文件 | 作用 |
| --- | --- |
| `verify_final.py` | 只读核验当前维护归档：哈希、`src/verify.py`、BigInt replay，并对照 `docs/reports/v17.json` 与逐题比较 JSON；`--check` 断言报告一致 |
| `README.md` | 本文件 |

V17 最终方案用到的唯一新增算法源码在 `../joint-search/reconnect_multi.{cpp,hpp}`
（`reconnect` 的独立副本，`Boundary::prepare` 多一行
`if (mode&8) style=5+rng(2);`，`mode=15` 时启用多根边界偏置）。构建和运行入口是
既有的 `../joint-search/build.py`、`../joint-search/run.py`；最终序列的参数和
seed 逐轮列在 `docs/v17-2026-12-19.md`。

原来的逐轮脚本 (`r01_m0.py` … `r52_hslack8.py`)、逐轮报告/台账、47 份中间提交
CSV 以及 2026-12-20 清理的 10 份历史汇总 CSV（F0/H0/F/H、V7–V10、V8+V9
混合、136,743 里程碑等）都已从 main 树删除；它们仍可从 Git 历史取回
（逐轮中间件见 `git log --all --oneline --grep='V17 R'`，清理的 CSV 见提交
`12c4f21`）。

## 验证

在 `competitions/santa-2026/` 下：

```sh
python research/v17/verify_final.py --check
python src/verify.py data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv
node research/joint-search/replay.cjs data/puzzles.csv submissions/joint-best-per-puzzle-score-132487.csv
```

预期：`validated=1000`、`score=132487`、`max_steps=293`，Python 与 BigInt 一致，
`puzzles_sha256=b0c70d…0428`。`docs/reports/v17.json` 保存同一份当前结果，
`docs/reports/v17-final/summary.json` 与 `docs/v17-2026-12-19.md` 保留整理前的
V17 F/H 对照记录。

未改默认 V12 求解器或 `main` 的求解入口；未提交 Kaggle。
