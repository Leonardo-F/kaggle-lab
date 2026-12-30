# v27 harvest：从 v26 dev 的 v21 对照回收两步

`harvest.py` 从当前 131,393 候选出发，扫描 `experiments/`、`docs/`、`research/`
下所有 `id,program` CSV（1,219 个文件，877 个带行），只接受严格更短且
`algorithms.common.replay` 合法的程序。找到的两步都是 v26 dev v21 对照留下的
`scored_0426 138→137`、`scored_0335 179→178`（seed 20261225、10 CPU s 的合法输出），
其余归档没有更短项。输出 1000 题 **131,391**，Python/BigInt 双回放 1000/1000。

```sh
cd competitions/santa-2026
python research/v27-harvest/harvest.py
```

- 候选：`experiments/v27-harvest/merged-v27-best-131391.csv`
  （SHA-256 `80e41173…cd92f`）。
- 回执：同目录 `summary.json`、`.python.json`、`.bigint.json`；
  `docs/reports/v27-harvest/summary.json` 只读副本。
- 不改 `submissions/latest.json`、main 或默认版本；v26 的 check 继续封存。
