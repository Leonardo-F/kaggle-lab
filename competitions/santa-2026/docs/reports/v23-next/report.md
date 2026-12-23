# v23-next 汇总：131,503 → 131,426（lead pass / gap200 / variants / signal / exactset）

2026-12-24，`research/santa-roadmap`。所有结果本地步数、双回放验证；未改
`submissions/latest.json`、main、默认版本；没有提交 Kaggle。

## 本轮各线的结果

| 线 | 输入 → 输出 | 严格改善 | 说明 |
|---|---:|---:|---|
| v21 10 s 全量 pass（seed 20261229，8×25-id chunk） | 131,503 → 131,468 | −35 / 31 题 | 见 `lead/pass1/summary.json` |
| gap200：按公开 frontier gap 选 200 题 × 30 s（seed 20261230） | 200 题 41,606 → 41,584 | −22 / 17 题 | 见 `research/v23-next/gap200/`、`docs/reports/v23-next/gap200.md` |
| variants：全归档 value-set 池 6,934 条 / 990 题 + 10 s pass（seed 20261231） | 131,503 → 131,467 | −36 / 31 题 | 见 `docs/reports/v23-next/variants.md` |
| signal：从零选择 × v21 在新 100 题复核 | 裸分 +5；接 v21 后 A−B=+11 | **NOT CONFIRMED** | 预注册门槛 G3、G5 失败；见 `signal.md` |
| exactset：5 道 dev 题的局部 MILP | optimal = 当前 \|S\|，5/5 | 0 | 见 `exactset.md` |
| 全归档扫（signal after-B 里有 1 题较短） | 131,427 → 131,426 | −1 | `scored_0606` 156→155 |

逐题取短合并（按顺序 lead→gap200→variants→signal）后：

- **131,503 → 131,426**（−77，47 题；来源分布见 `sources.csv`）
- 1,000/1,000 `src/verify.py` + BigInt replay，最长 290，
  SHA-256 `ea27541981df9468b6dc82b60fa22b79d0f3f7936f89160072bef15186efb83a`。
- 候选文件：`experiments/v23-next/merged-v23-best-131426.csv`。

## 限制

- 各 pass 单 seed，单次；同 seed 无对照时不能归因 variants。
- signal 复核（全新 100 题）**未确认** +22 的从零选择信号：接 v21 后 Σ(A−B)=+11
  （门槛 ≥8 ✓，B 严格胜 24 ≥5 ✓，但去掉最大胜题 +9 后只有 +2 <4 ✗），且一题
  8.3 s 超 6 s 预算是 G5 ✗。裸分 Σ(A−B)=+5（v22 是负的）方向翻转。
- exactset 的 optimal 只对给定邻域 U 成立（U=S 或 S∪top-12 一步候选）。
- 冻结的 protocol 与阈值没改；本轮的数字均为本地研究。
