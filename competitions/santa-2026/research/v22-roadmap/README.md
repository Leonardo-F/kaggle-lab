# v22 roadmap 研究代码（2026-12-23）

对应总览：`docs/reports/v22-roadmap/report.md`。三条同预算 A/B 都未过门槛；逐题取短
的研究候选 131,532 是合法结果但**不是**机制通过，不改 `submissions/latest.json`。

- `cohorts.py` → `cohorts.json`、`{dev,holdout}_puzzles.csv`：按 hash 冻结的
  dev 24 / holdout 100（排除旧实验 ID）。
- `fromzero/`：① 诊断（`scoredump.hpp` + `scorebuild.py` + `diagnose.py`，222/5406
  price→编译步数 inversion）、两阶段选择影子（`compilebuild.py`、`chain.py`、`run.py`）、
  接同一 v21 3 s 的 `after_optimizer.py`、`measure_cpu.py`。
- `window_rewrite.py`（窗口/边界 + mini 重建原型）、`window_scan.py`（全窗口预扫描，
  `docs/reports/v22-window/dev-scan.txt`）、`window_ab.py`（同预算 A/B）。
- `scheduling/`：③ 的 freeze / 历史证据 / run.py（子代理实现，规则见其 README）。
- `merge_round.py`：所有源逐题严格取短 → `experiments/v22-roadmap/merged-v22-best.csv`。

所有运行都从 `competitions/santa-2026/` 执行；原始大文件在 git-ignored 的
`experiments/v22-roadmap/`。没有改动 `src/` 或默认求解器。
