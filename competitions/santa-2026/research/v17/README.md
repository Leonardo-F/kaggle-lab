# Santa 2026 V17 · 最终方案

最终结果（1,000/1,000 本地题面双回放）：

| 路线 | 文件 | 分数 | 最长 | SHA-256 |
| --- | --- | ---: | ---: | --- |
| 独立 F | [`submissions/joint-fresh-score-133345.csv`](../../submissions/joint-fresh-score-133345.csv) | **133,345** | 294 | `41ead19e…f571e6` |
| 历史融合 H | [`submissions/joint-hybrid-score-132487.csv`](../../submissions/joint-hybrid-score-132487.csv) | **132,487** | 293 | `2b276c52…426fc9` |

完整方案、R01–R53 全部尝试与失败记录见
[`docs/v17-2026-12-19.md`](../../docs/v17-2026-12-19.md)。

## 本目录保留的东西

| 文件 | 作用 |
| --- | --- |
| `verify_final.py` | 只读核验两份最终 CSV：哈希、`src/verify.py`、BigInt replay、逐题 H≤F 与互比；`--check` 与 `docs/reports/v17-final/summary.json` 对比 |
| `README.md` | 本文件 |

最终方案用到的唯一新增算法源码在 `../joint-search/reconnect_multi.{cpp,hpp}`
（`reconnect` 的独立副本，`Boundary::prepare` 多一行
`if (mode&8) style=5+rng(2);`，`mode=15` 时启用多根边界偏置）。构建和运行入口是
既有的 `../joint-search/build.py`、`../joint-search/run.py`；最终序列的参数和
seed 逐轮列在 `docs/v17-2026-12-19.md`。

原来的逐轮脚本 (`r01_m0.py` … `r52_hslack8.py`)、逐轮报告/台账以及 47 份中间
提交 CSV 已在清理中从 main 树删除；它们仍可从 `research/santa-roadmap` 的
Git 历史中按轮次取回（`git log --all --oneline --grep='V17 R'`）。

## 验证

在 `competitions/santa-2026/` 下：

```sh
python research/v17/verify_final.py
python research/v17/verify_final.py --check
```

预期：`fresh` 133,345 / `max_steps` 294；`hybrid` 132,487 / `max_steps` 293；
两者 `validated=1000`，Python 与 BigInt 一致，H 在 400 题严格短于 F、600 题
等长、没有一题更长。`docs/reports/v17-final/summary.json` 保存了同一份结果。

未改 `submissions/latest.json`、生产求解器或 `main` 的求解入口；未提交 Kaggle。
