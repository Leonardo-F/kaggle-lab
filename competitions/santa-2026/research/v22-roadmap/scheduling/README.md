# v22 roadmap thread ③: same-CPU-budget puzzle scheduling A/B

> **结果（运行后补记）**：dev gate 未通过（H=A=B=3327，sum(A−B)=0）。用户随后明确
> 要求用同一冻结配置补跑 100 题 holdout 一次：H=11958、A=11957、B=11958、
> sum(A−B)=−1（胜/平/负 0/99/1）；这是 report-only 复核，不是门槛通过，也不推翻
> dev 失败。详见 [report](../../../docs/reports/v22-scheduling/report.md)。

本目录冻结“把同一份总 CPU 预算按题分配”的最小 A/B 协议。它只研究预算调度，不改变算子：
A（uniform）每题 `T` 秒；B（adaptive）先每题 `t_probe` 秒做探针，再按冻结规则把剩下的
`N*T - N*t_probe` 秒平均分给选中的 `K=N/4` 题。两臂的请求 CPU 合计逐字节相等，算子、
flag 与 seed 完全相同。

冻结文件：[freeze.json](freeze.json)。规则证据（仅历史日志）：
[history_evidence.json](history_evidence.json)、[history_evidence.py](history_evidence.py)。
运行脚本：[run.py](run.py)。实验运行后证据在 `docs/reports/v22-scheduling/`，临时产物在
被 git 忽略的 `experiments/v22-roadmap/scheduling/`。

## 固定输入与规则

- 题目 `data/puzzles.csv` SHA-256 `b0c70d…0428`；基线 `experiments/merged-best-131535.csv`
  SHA-256 `a220e2…e4e2`（score 131535，不是 131590）。
- 冻结 cohort：dev 24（8/8/8），holdout 100（24/21/55）；不改 cohort。
- 算子：v21.6 `v21_triwalk_pro`，`--cpu --multi-temp --threads 1`，同一 seed
  **20261228**，其余全部默认；不用 `--two-stage-frac`、`--relax-regs`，不换 operator。
- 探针字段（该 v21 日志行）：`probe_gain = -d`、`diversity = #{rb,mx,hc,beam: g>0}`、
  `capped_sum_g = min(g_rb+g_mx+g_hc+g_beam, 500)`。
- 排序键（升序取前 K）：`(-probe_gain, -diversity, -capped_sum_g, sha256(id))`；最后一项
  是固定 tie-break。dev 取 6 题，holdout 取 25 题。

### 历史证据（10s v21 日志；只用来设计规则）

把历史 10 s 千题 pass 当作“探针”的代理（不是对 1 s 实测的估计），只看默认算子、无
变体的相邻 pass：p1→p2、p2→p3、p5→p6（244 个 win 行 / 2756 个 zero 行）。
近一次 pass 有 gain 的题，下一次 pass 再次 gain 的频率是 **39/244 = 16.0%**，
无 gain 是 **154/2756 = 5.6%**；gain=1 为 14.2% (n=197)，gain=2 为 22.9% (n=35)，
gain≥3 为 25.0% (n=12)。在无 gain 的题里，diversity=4 为 6.1% (n=2269) 对
diversity<4 为 3.1% (n=487)。sum_g≥1000 的下一 pass 成功率仅 2.0% (n=147)，
所以 capped sum 只作第三排序键（cap=500）。把该规则的历史回溯到 25% top-quartile，
平均每次 24 题 cohort 的预期 lift 只有 **+0.88 saved**（三次：+1.51、−0.19、+1.32），
说明真实效应很小；含 p4-var 的五次转移为 +0.68。这个背测不参与在线选择。

## 预算（已冻结，dev/holdout 同配置）

| stage | N | T | probe/题 | K | 每题 top-up | B 总计 | A 总计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 24 | 3 s | 1 s | 6 | 8 s | 24+48=72 CPU s | 72 CPU s |
| holdout | 100 | 3 s | 1 s | 25 | 8 s | 100+200=300 CPU s | 300 CPU s |

`N*T = N*t_probe + K*((N*T - N*t_probe)/K)` 恰好相等。选中题共 9 s（1+8），未选中 1 s。
用 `resource.getrusage(RUSAGE_CHILDREN)` 量真实子进程 CPU，要求实测 `B/A` 的绝对相对
偏差 ≤ 0.02；最多 8 个并发单线程 v21 进程，不重试。

## 门（先 dev 一次，过了才 holdout 一次）

dev 必须全部满足：`sum(saved_B - saved_A) = sum(A-B) ≥ 4`；严格 `A-B>0` 的题至少 2 道；
去掉最大的一个 `A-B` 后 `sum(A-B) ≥ 1`；两臂 `src/verify.py` 与
`research/joint-search/replay.cjs` 全部合法且 JSON 一致；请求 CPU 精确相等；实测 CPU 比
在 ±2% 内；无非法候选、无缺失/重复 shard 输出；探针字段覆盖 24/24；恰好 top-up K 题。
dev 失败时原协议停止，不继续 holdout。运行后用户明确要求用同一冻结配置补跑一次，
只作 report-only 复核（`run.py holdout-report-only`，见报告 §4）；原规则、预算和
门槛未改，holdout 仍用同一阈值评估。

## 复现

```sh
cd competitions/santa-2026
python3 research/v22-roadmap/scheduling/run.py check    # 冻结/输入哈希校验，不跑 v21
python3 research/v22-roadmap/scheduling/run.py dev      # 仅一次
python3 research/v22-roadmap/scheduling/run.py holdout  # 仅 dev gate 通过
python3 research/v22-roadmap/scheduling/run.py holdout-report-only  # 用户要求的 report-only 复核
python3 research/v22-roadmap/scheduling/run.py finalize # 重建 ledger/summary
```

主结果：`docs/reports/v22-scheduling/report.md`；机器可读：
`docs/reports/v22-scheduling/summary.json`、`ledger.json`、`ledger.csv`；验证 JSON 在
`validation/`。holdout 的 hash 在冻结前已固定，本规则没有用 holdout 结果设计；但历史日志
覆盖全 1000 题（含 holdout），因此这不是“未见题”的泛化声明。没有 git commit / push，
没有改 `src/`、default solver、`submissions/latest.json`。
