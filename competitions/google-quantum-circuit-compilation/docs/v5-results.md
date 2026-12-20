# Google VQCC V5 clean-room 阶段结果（2026-12-20）

> **2026-12-20 收尾**：用户按“方案 1”接受当前 **7.64903** 为最终状态（DQI 为
> 历史结构 baseline；Invsqrt/DFTHCSOS 为新 V5 算法），随后完成 M4：新增
> `v5/cli.py`（build/verify/score/gate）与 [`v5/REPRODUCE.md`](../v5/REPRODUCE.md)，重写赛题
> `README.md`，删除旧 `qcc.py`/`algorithms/`/`experiments/`/`benchmarking/` 与旧
> 文档入口（Git 历史 `cda9fba` 及之前可查）。

本地原版验证器、默认测量预算的合法组合为 **7.64903**；高于 V3.7 主线
`6.43211` 与 V4 历史最佳 `7.34171`。**不是 Kaggle 成绩**，也还没有替换
主线运行时。最大保留：DQI 项仍是移植的历史结构 baseline，不是新读出。

## 当前三题（V5 组合 v4）

| 子题 | 成本 | 关键资源 | 原版默认预算回执 |
| --- | ---: | --- | --- |
| Invsqrt | 163,945.58 | Q=89，mean Toffoli 1594，35 rot，err/tol 0.9175 | 64-shot PASS，200,540,928 shots |
| DQI | 1,013,400,295,213.04 | Q=957，mean T 928,860 | 102,400-shot PASS，0 错（**旧结构 baseline**） |
| DFTHCSOS | 2,290,606,086.12 | Q=667，T=68,835，λeff=49.890，err1/err2=0.00658/0.01899 | 64-shot PASS，254,464 shots |

组合 `overall_score = 7.649034990414156`，见
[`v5/results/combined_v4.json`](../v5/results/combined_v4.json) 与
[`v5/results/gate_v4.json`](../v5/results/gate_v4.json)。复算命令（赛题目录）：

```bash
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python -B -m v5.gate \
  --output v5/results/gate_v4.json
```

## 本轮推进轨迹

| 组合 | Invsqrt | DQI | DFTHCSOS | 组合分 |
| --- | ---: | ---: | ---: | ---: |
| V3.7 主线 | 304,936.67 | 1,013,400,295,213.04 | 2,071,095,156.03 | 6.43211 |
| V4 历史 | 258,237.05 | 996,155,842,651.56 | 1,673,067,618.95 | 7.34171 |
| V5 v1 | 167,447.64 | 1,013,400,295,213.04 | 2,475,378,857.88 | 7.40144 |
| V5 v2 | 165,536.71 | 同上 | 2,475,378,857.88 | 7.42982 |
| V5 v3 | 165,536.71 | 同上 | 2,290,606,086.12 | 7.62445 |
| **V5 v4** | **163,945.58** | 同上 | **2,290,606,086.12** | **7.64903** |

## 各题本轮成果

### Invsqrt（新算法，v5 最佳）

`v5/invsqrt/circuit_v4.py`：奇偶归一化 + 256 项中心二次表（F=(28,19,8)）+
有符号数字 Horner + deferred-phase 加法器对；去掉 V0 恒一位、parity 并入
归一化、长窗口 deferred / 短窗口 ripple；v5 用 3-block carry split 把 Q 从
91 压到 89（Toffoli 1571→1594）。v1 195,769.45 → v4 165,536.71 → v5
163,945.58（−16.26%）。64-shot `worst_error/tolerance=0.9175`，Q=89、mean
Toffoli 1594、35 rotations。回执：`v5/invsqrt/results/invsqrt_v5_64shot.json`。

### DFTHCSOS（新 loader + 新 11-bit 角表，最佳 2.2906e9）

来源是官方基线 12 位角表，自主做 11-bit 量化与重编码：权重 L-BFGS →
两轮高分梯度行角字离散优化 + 权重重拟合（error_2 0.02504→0.01899），
one-body 行重编码到 11-bit 提交 h1' 本征基（error_1=0.00658）；H2_I 固定
官方基线。`brot=11`、J=3、low6/bank4、shared-low：25 路 ANGLE、127 qubits
上限、angle T=55,378、heuristic 13,457；`v5/dfthcsos/quant11_candidate.py`
与原版 1/4/64-shot 回执在 `v5/dfthcsos/results/quant11_*`。
此前 J=3 12-bit 候选 2.475e9、J=2 12-bit 候选 2.534e9。
E1 谱–块字典仍是连续门失败（error_2=0.244），见 `E1_REPORT.md`。

### DQI（旧结构 baseline；新读出仍缺电路）

全尺寸旧结构 baseline 经原版 102,400-shot PASS（与 V3.7 电路逐字节相同，
控制项）。新读出走 half-Euclid 路线：even/odd 分解 + Bezout Ψ 使 ΨD'≡1
mod D，全尺寸 4/4 数值通过且不再需要 q_L/选 L；朴素投影 0.916e12，transposed
K 可到 0.71e12。仍缺可逆 half-EEA、70-word 布局与 transposed K；小域可逆
Bezout 原型已验证。预算审计：当前 1.0134e12 到 0.803e12 需 T≤736,012（−20.8%）
或 Q≤851.9（不可能）；`_inverse_phase` 省 80,920 T 会导致相位错。
见 `v5/dqi/README.md`、`v5/dqi/results/readout_budget_audit.json`。

## 到 ≥8.0 还差什么

当前 7.64903，到 8.0 还需 **1.144× 乘积改善**（几何平均 1.046×）。固定另外
两题时：DQI ≤0.886e12、或化学 ≤2.002e9、或 Invsqrt ≤143.3k。三条路里
DQI half-Euclid 新读出：全尺寸数值 4/4 通过，naive 投影 0.916e12、transposed K
0.71e12；但仍卡在可逆 half-EEA/70-word 布局。**已收尾**：用户按方案 1 接受
7.64903；M4 已把旧 `qcc.py`/`algorithms/`/`experiments/`/`benchmarking/` 移除并
整理复现入口（见 `../v5/REPRODUCE.md`）。未 `git push`。

## 复现/证据索引

- `v5/tests`：20 项（含 import hygiene、成本、模型/电路样本、gate、CLI）。
- `v5/results/{combined_v1,v2,v3,v4}.json`、`gate_v1..4.json`。
- 候选与回执：`v5/invsqrt/results/`、`v5/dfthcsos/results/`、`v5/dqi/results/`。
- 方案：[v5-cleanroom-plan.md](v5-cleanroom-plan.md)。


## Goal round 3 结局（阻塞）

组合停在 **7.64903**；超过 7.34171 的门槛已达成，但 ≥8.0 与 DQI 全新读出未达。
本轮两条 DQI 局部路线均得到否定证据：

- 删 extraction 重复 `_inverse_phase`（省 80,920 T）：小域实验相位 7/8 错，不能白拿；
- Q 压缩：selector Q=957 = 876 state + 48 状态字 + 12 inverse target + 21 cubic
  workspace，无局部压到 ≤941 的办法；`_scale_frame` 重排仅能把 synthesis
  946→922，selector 仍卡住。
- half-Euclid 路线：`D=E²+zO²`、Bezout `Ψ=B²+zA²`、`ΨD'≡1 mod D` 全尺寸 4/4
  数值通过；GF(16)/GF(4096) 小可逆 Bezout 原型 PASS（1 步 567 T、2 步 1,323 T）。
  仍缺可逆 half-EEA 的 pivot/degree 路由、70-word 布局、transposed K。

要跨 8.0 必须结构性重写 DQI 前端/空间布局（或更低 workspace 的 12-bit 逆元）。
后续：用户按方案 1 接受 7.64903；M4 已移除旧运行时（Git 历史 `cda9fba` 及之前
可查）并补齐 `v5/cli.py`、`v5/REPRODUCE.md`。
