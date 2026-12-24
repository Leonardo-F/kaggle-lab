# v25-next：13 万继续；131,415 → 131,393；cone-surgery/union-exact 无收益

2026-12-24。本地步数口径，未改 `submissions/latest.json`、main、默认版本；未提交 Kaggle。

| 尝试 | 输入 → 输出 | 改善 |
|---|---:|---:|
| pass3：v21 10 s 全量（seed 20261235） | 131,415 → 131,404 | −11 / 11 题 |
| pass4：v21 10 s 全量（seed 20261236） | 131,404 → 131,398 | −6 / 5 题 |
| variants2：同 variants 池 10 s（seed 20261237） | 131,404 → 131,398 | −6 / 6 题 |
| 逐题合并 pass4 + variants2 | **→ 131,393** | −11 净 |

- 当前候选 `experiments/v23-next/merged-v23-best-131390.csv`（实际 131,393）；
  1,000/1,000 `src/verify.py` + BigInt replay 一致，最长 290，SHA-256
  `2851f5b13be6791d4fb7d7e05db1b6205c87842e1177d7ce8abb60b01d790968`。
- 两轮新机制均无收益：`union-exact`（多父并集上的最小闭合 MILP，8 题，多处 proved
  optimal=|S|）与 `cone-surgery`（5 道高 gap 题，25,923 个 1-step 候选锥、543 个
  2-step 锥、60 个 shortcut MILP 都未得 |S'|<|S|）见
  `docs/reports/v24-union-exact.md`、`docs/reports/v25-cone-surgery.md`。
- 轨迹：131,503 →（v23）131,426 →（gap2/pass2）131,415 →（pass3）131,404 →
  （pass4+variants2）131,393。
- 边际：v21 10 s pass 的收益 35 → 6 → 11 → 6；30 s gap200 22 → 6。结构型新机制
  （union exact、cone surgery）目前也都是 0。距 120,000 仍差 11,393。
