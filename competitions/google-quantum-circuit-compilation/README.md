# Google Quantum AI — Verifiable Quantum Circuit Compilation（V5 clean-room）

本赛题目录的当前运行时是 **V5 clean-room** 重构：三题由本仓库的自主算法生成，
用未修改的官方验证器、按默认测量预算在本地取得 PASS。按三题本地成本计算的
组合分为 **7.64903**，超过 V3.7 主线 6.43211 与 V4 历史最佳 7.34171；
≥8.0 的目标未达成。**不是 Kaggle 成绩。**

| 子题 | 成本 | 关键资源 | 默认预算回执 | 来源 |
| --- | ---: | --- | --- | --- |
| Invsqrt | 163,945.58 | Q=89，mean Toffoli 1594，35 rotations | 64-shot PASS（200,540,928 shots） | 新 V5 算法：`v5/invsqrt/` |
| DQI | 1,013,400,295,213.04 | Q=957，mean T 928,860 | 102,400-shot PASS | **历史结构 baseline 移植**（控制项，非新读出） |
| DFTHCSOS | 2,290,606,086.12 | Q=667，T=68,835，λeff=49.890 | 64-shot PASS（254,464 shots） | 新 V5 11-bit 角表 + XOR loader：`v5/dfthcsos/` |

组合记录：[v5/results/combined_v4.json](v5/results/combined_v4.json) ·
[v5/results/gate_v4.json](v5/results/gate_v4.json)。

**DQI 的保留**：全尺寸 DQI 目前是移植的历史 Schur 前端 + 旧读出 baseline（与
旧 V3.7 电路逐字节相同）。新的 half-Euclid 预像读出已通过全尺寸数值验证与
小域可逆 Bezout 原型，但还缺可逆 half-EEA、70-word 布局与 transposed K 电路；
详见 [v5/dqi/README.md](v5/dqi/README.md)。`Invsqrt` 与 `DFTHCSOS` 是本轮新算法。

## 入口与复现

从本赛题目录运行（Python 3.11+，`pip install -r requirements.txt`）；官方数据
解压到本地后设置 `V5_OFFICIAL_ROOT`（指向含 `verifiers/` 的目录，不随仓库分发）。

```bash
# 1) 复算三份已存默认预算回执的 gate（预期 7.649034990414156）
python -B -m v5.cli gate

# 2) 从源码重建官方提交布局到 /tmp/v5-submission
python -B -m v5.cli build --task invsqrt --output /tmp/v5-submission
python -B -m v5.cli build --task dfthcsos --output /tmp/v5-submission
python -B -m v5.cli build --task dqi --output /tmp/v5-submission   # 约 543 MB，数分钟

# 3) 原版验证器复验并写回执（默认预算；本机总计约数分钟）
python -B -m v5.cli verify --task all --submission /tmp/v5-submission \
  --data-root "$V5_OFFICIAL_ROOT" --report-dir /tmp/v5-reports --workers 8
```

完整步骤、预期 SHA-256 与耗时见 [v5/REPRODUCE.md](v5/REPRODUCE.md)；方案与
探索/负结果见 [docs/v5-results.md](docs/v5-results.md) 与
[docs/v5-cleanroom-plan.md](docs/v5-cleanroom-plan.md)。

`python -m v5.cli` 子命令：`build`（Invsqrt/DFTHCSOS/DQI 候选）、`verify`
（官方验证器封装 + 回执）、`score`（校验回执并计算组合分）、`gate`（同
`score`，但未过 7.34171 门槛时非零退出）。V5 不 import 旧的 `algorithms/`、
`experiments/`、`benchmarking/`、`qcc.py` 模块（import 卫生测试强制）。

## 测试

```bash
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s v5/tests -t . -p 'test_*.py' -v
```

20 项：契约/成本、import 卫生、Invsqrt 数值模型与电路样本、DQI 小域/数值、
DFTHCSOS 成本与 loader、gate、CLI。

## 目录

- `v5/` — 当前运行时：`spec.py`（官方契约常量与 verifier 哈希）、`common/`
  （成本、官方验证器封装）、`invsqrt/`、`dqi/`、`dfthcsos/`、`gate.py`、
  `cli.py`、`tests/`、`results/`。
- `docs/v5-results.md` — V5 结果、推进轨迹与未完成项；`docs/v5-cleanroom-plan.md`
  — 原始方案与里程碑。
- `requirements.txt` — numpy、scipy、kickmix（PyPI 1.0.0）。
- 旧 V2.10 / V3.7 / V4 实现与旧文档入口已在 M4 从当前树移除，可在 Git 历史
  `cda9fba` 及之前查看。

## 提交格式提醒

官方提交根目录需有 `invsqrt.kmb`、`dqi.kmb` 和 `dfthcsos/`（从 0 连续编号的
`angle_k_*.kmb` 与 `submission.npz`，NPZ 键 `U/W/H2_I/H1_I/Hsym_lower/tree_edges`）。
`python -m v5.cli build` 生成此布局；`verify` 按官方规格调用本地验证器。
