# V5 复现与验收记录（M4）

这是 2026-12-20 的 V5 clean-room 最终状态：三题都用未修改的原版验证器、默认
测量预算在本地取得 PASS。**不是 Kaggle 成绩**，也没有执行 `git push`。
详细的探索与负结果见 [../docs/v5-results.md](../docs/v5-results.md)。

## 最终结果

| 子题 | 成本 | 关键资源 | 默认预算回执 |
| --- | ---: | --- | --- |
| Invsqrt | **163,945.58** | Q=89，mean Toffoli 1594.0，35 rotations，worst err/tol 0.9175 | [invsqrt_v5_64shot.json](invsqrt/results/invsqrt_v5_64shot.json)，64-shot PASS，200,540,928 shots |
| DQI | 1,013,400,295,213.04 | Q=957，mean T 928,860 | [full_old_verify102400.json](dqi/results/full_old_verify102400.json)，102,400-shot PASS |
| DFTHCSOS | **2,290,606,086.12** | Q=667，T=68,835，λeff=49.890，err1/err2=0.00658/0.01899 | [quant11_64shot.json](dfthcsos/results/quant11_64shot.json)，64-shot PASS，254,464 shots |

组合 `overall_score = 7.649034990414156`（门槛 7.34171），记录在
[results/combined_v4.json](results/combined_v4.json) 与
[results/gate_v4.json](results/gate_v4.json)。**注意**：DQI 是移植的历史结构
baseline（控制项，与旧 V3.7 电路逐字节相同），不是全新 V5 读出；新 half-Euclid
读出只有数值验证（4/4）和全尺寸门数投影，缺可逆 half-EEA/70-word 布局/
transposed K 电路，见 [dqi/README.md](dqi/README.md)。

## 环境

```bash
cd competitions/google-quantum-circuit-compilation
python -m pip install -r requirements.txt   # numpy, scipy, kickmix
export V5_OFFICIAL_ROOT=/path/to/google-verifiable-quantum-circuit-compilation
```

官方数据（含 `verifiers/`）不随仓库分发；`V5_OFFICIAL_ROOT` 指向本地解压目录。
本次验收用 Python 3.13.2、numpy 2.3.5、scipy 1.17.0、PyPI `kickmix==1.0.0`。

## 1. 复算已存回执的 gate

```bash
PYTHONDONTWRITEBYTECODE=1 python -B -m v5.cli gate
# 等价：python -B -m v5.gate --output v5/results/gate_v4.json
```

输出应含 `"overall_score": 7.649034990414156`、`"gate_passed": true`，并检查
三份回执的 status=PASS 与默认预算 shots 数（200,540,928 / 102,400 / 254,464）。

## 2. 从源码重建提交目录

```bash
python -B -m v5.cli build --task invsqrt --output /tmp/v5-submission
python -B -m v5.cli build --task dfthcsos --output /tmp/v5-submission
python -B -m v5.cli build --task dqi --output /tmp/v5-submission   # 约 543 MB，本次 442 s（负载下）
```

产物是官方提交布局：`invsqrt.kmb`、`dqi.kmb`、`dfthcsos/{angle_k_*.kmb, submission.npz}`。
已核对：Invsqrt 重建 SHA-256 为
`9efa8190749245379b648c4a7605c78f78a02551087303c2eff6ddcd0a033660`，与回执
`circuit_sha256` 相同；DFTHCSOS 由 `dfthcsos/results/quant11_candidate.npz`
（SHA-256 `6e9c9c41…b2f264`）重建为 25 路 ANGLE（`angles_toffoli_per_pass=27,689`）
+ `submission.npz`（SHA-256 `08be5c7f…4f89`）；DQI 重建（本次 442 s、
542,881,010 B、Q=957、static T=942,378）SHA-256 为
`49e65ae7c58115fb4d4cacae0edaa3fc8fdcb73812fd2d5e9a04022d36720baa`，与
`full_old_static.json` 对应的旧 baseline 一致。

## 3. 用原版验证器复验

```bash
python -B -m v5.cli verify --task all --submission /tmp/v5-submission \
  --data-root "$V5_OFFICIAL_ROOT" --report-dir /tmp/v5-reports --workers 8
```

`verify` 调用 `verifiers/` 中未修改的脚本，并把 JSON 回执写到
`/tmp/v5-reports/{invsqrt,dqi,dfthcsos}_verify.json`。预期：
Invsqrt 163,945.58（64-shot）、DQI 1,013,400,295,213.04（102,400-shot）、
DFTHCSOS 2,290,606,086.12（64-shot）。耗时受机器负载影响；本次记录分别约
160 s、3.5 min、78 s。

快速 smoke：`--shots 1` 只用于检查链路（Invsqrt 1-shot 分数约 163,945；
DFTHCSOS 1-shot 11 s）。**默认预算回执才算有效成绩**。

## 4. 产出来源（可复跑）

- **Invsqrt**：`v5/invsqrt/circuit_v5.py::build_full` → `invsqrt.kmb`。
  数字模型在 `model.py`（256 项中心二次表）；候选/回执在
  `v5/invsqrt/results/invsqrt_v5*`。Q=89、mean Toffoli 1594、35 rotations。
- **DFTHCSOS**：`v5/dfthcsos/quant11_candidate.py::build` 从
  `results/quant11_candidate.npz`（已提交数组 + 11-bit 角字）构建 25 路
  XOR loader（`loader.py`），六数组 `U/W/H2_I/H1_I/Hsym_lower/tree_edges`
  写入 `submission.npz`。11-bit 角表的数值优化历史见
  `v5/dfthcsos/QUANT11_REPORT.md` 与 `results/quant11_summary.json`。
- **DQI**：`v5/dqi/fullsize_frontend.py::build_full_baseline` 构建
  `dqi.kmb`；代码在 `v5/dqi/frontend/`（历史 Schur 前端移植）与
  `v5/dqi/` 下的分析原型。**这是旧结构 baseline，不是新读出**；不要把它
  当作新算法。新读出数值/预算记录在 `half_euclid_probe.py`、
  `half_euclid_small.py`、`results/readout_budget_audit.json`、
  `results/round3_engineering_audit.json`。

## 5. 测试

```bash
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s v5/tests -t . -p 'test_*.py' -v
```

20 项：契约/成本、import 卫生（V5 不 import 旧 `algorithms/experiments/qcc`）、
Invsqrt 模型与电路样本、DQI 小域/数值、DFTHCSOS 成本/loader、gate、CLI。

## 6. 旧运行时

M4 已把旧 `qcc.py`、`algorithms/`、`experiments/`、`benchmarking/` 和旧文档入口
从当前树移除（旧实现与回执仍可在 Git 历史 `cda9fba` 及之前查看）；当前树只有
V5 clean-room 入口。V5 不依赖旧检查点或旧候选文件。
