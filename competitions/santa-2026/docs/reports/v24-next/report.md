# v24-next：继续 v21 passes，131,503 → 131,415

2026-12-24。接 v23 的 131,426 之后又做了两条同预算的便宜尝试；仍在本机本地步数
口径，未动 `submissions/latest.json`/main/默认版本，未提交 Kaggle。

## 本轮结果

| 尝试 | 输入 → 输出 | 严格改善 | seed |
|---|---:|---:|---:|
| gap2：按公开 frontier ledger gap 最大 200 题 × 30 CPU s | 200 子集 43,557 → 43,551 | −6 / 5 题 | 20261234 |
| 全量 v21 10 s pass（chunked） | 131,427 → 131,421 | −6 / 6 题 | 20261233 |
| 合并（gap2 → 131,426；pass2 → 131,420） | **→ 131,415** | −11 | |

- 改善题：gap2 的 `scored_0023 / 0658 / 0155 / 0906 / 0685`，pass2 的
  `scored_0010 / 0083 / 0156 / 0507 / 0804` 等各 −1。
- 当前候选 `experiments/v23-next/merged-v23-best-131410.csv`（实际 131,415，文件名
  留旧标记）；1,000/1,000 Python `src/verify.py` + BigInt replay 一致，最长 290，
  SHA-256 `0ecde72835d38e9a60c8a9f3020166d1fc1787207b6c83501a83e915768059ed`。
- 本轮之前：v23 带来 131,503→131,426（−77：lead pass1 −35、gap200 −20 净、variants −21、
  signal archive −1）。见 `docs/reports/v23-next/report.md`。

## 观察

- 同样 10 s 全量 pass，上一轮（131,503 起）−35，这次（131,427 起）只有 −6；30 s 的
  gap200 上一轮 −22，这次 −6。局部 anneal 的边际在快速衰减。
- 公开 frontier ledger（124,492）比 131,415 低 6,923；按 family 的差：
  independent 3655、mixed 1897、multiplicative 1018、shared 365、tiny 0。
  gap 最大题 scored_0729 差 31。
- 新机制 union-exact（多父 value-set 并集 U 上的 MILP 最小闭合集）正在做；
  目前 8 道高 gap 题的 core / union 检查 **未发现严格改进**（若干 U 已证 optimal=|S|）。
