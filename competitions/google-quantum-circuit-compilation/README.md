# Google Quantum AI — Verifiable Quantum Circuit Compilation

V2.10 Pilot 是仓库的稳定参赛组合。参赛者报告的 Kaggle 实测总分为 **5.78100**，按三题本地成本计算的预测为 **5.810299**。Kaggle 子分未知。[官方赛题](https://www.kaggle.com/competitions/google-verifiable-quantum-circuit-compilation) · [成本、验证范围和哈希](docs/pilot.json)

| 子题 | Pilot 版本 | 职责 | 历史本地验证 |
| --- | --- | --- | --- |
| Invsqrt | V2.10 | 施加逆平方根相位，恢复输入并清理辅助位。 | 原版验证器覆盖全部 3,133,452 个合法输入，每个输入测量 1 次。 |
| DQI | V2.7 | 解码 Reed–Solomon 综合征，用经典掩码施加符号相位。 | 原版运行函数分 400 批执行 102,400 次测量，值和相位均零错误。汇总成本使用官方函数独立重算。 |
| DFTHCSOS | V2.8 | 为 FeMoCo 哈密顿量块编码加载 Givens 角。 | 原版验证器按完整预算通过，共 254,464 次测量。 |

## 统一入口

从本赛题目录运行，使用 Python 3.11+。使用本地的结果目录，完整 DQI 电路约 543 MB，构建还需要临时空间。

```bash
python -m pip install -r requirements.txt
python qcc.py baseline
python qcc.py build --chemistry-angles /path/to/angle_candidate.npz --output submissions/pilot
python qcc.py check --submission submissions/pilot --pilot --sdk
python qcc.py pack --submission submissions/pilot --pilot --output submissions/pilot.zip
python qcc.py check --submission submissions/pilot.zip --pilot
python -m unittest discover -s experiments -p 'test_*.py' -v
```

源码构建默认生成三题，并按 Pilot 清单验哈希。单题构建用 `--task invsqrt`、`--task dqi` 或 `--task dfthcsos`，输出到新目录。Invsqrt 和 DQI 只需仓库源码与依赖。DFTHCSOS 需要从自己的 V2.8 研究检查点取出 `angle_candidate.npz`，其 SHA-256 见清单的 `build` 字段。该检查点从官方 Starter Kit 的分解出发，保留了拟合后的分解和量化角度。编译器复现 ANGLE 线路与提交 NPZ。原始张量拟合属于独立的前置步骤。[方法和历史验证细节](docs/progress.md)

如持有原上传 Pilot，可从本地 ZIP 恢复，并运行上述 `check` 和 `pack`。恢复只读取提交格式内的文件，并按同一清单验哈希。

```bash
python qcc.py build --pilot-archive /path/to/your-pilot.zip --output submissions/pilot
```

`check` 检查布局、NPZ 键及文件哈希。`--sdk` 另外读取 Kickmix 线路并报告宽度和指令数。`--pilot` 要求成员和哈希精确匹配。打包输出按成员名排序，ZIP 包装字节可能与原上传包不同。构建和打包拒绝覆盖已有输出。

## V3.7 研究构建

用 `qcc.py build --profile v37` 显式选择自研化学候选。三题按默认测量预算取得的本地组合分为 **6.432109817661555**，DQI 采用经核验的精确分段执行。`check --resources` 可记录静态门数，`score --report` 根据三题本地验证回执计算几何平均。公开复现入口为 `qcc.py benchmark`。[研究路线、验证与复现](docs/v3.md) · [Q1 输入门禁与 Q2 工程补缺](docs/q1-input-audit.md)

2026-12-20：Q1 输入门禁检查确认官方包 34/34 文件哈希通过，但本机没有 V3.7/V4.4 的自有检查点与回执，候选对照未运行；已按路线图完成 Q2 工程补缺并停止。随后用户要求忽略旧方案、输出全新三题方案，见 [V5 clean-room 方案](docs/v5-cleanroom-plan.md)（目标线 >7.34171，尚未写新线路）。

## 官方验证与提交格式

接受 Kaggle 赛题规则后，将有权使用的官方数据解压至本地 `official/`，其中应有 `verifiers/`。以下命令以原版规格运行本地验证并输出回执。DFTHCSOS 的目录接口使用每地址 64 次测量。可用 `--task` 指定单题，并在支持盐值的验证器上用 `--salt` 固定盐值。官方默认全量验证计算开销较大。[竞赛规则](https://www.kaggle.com/competitions/google-verifiable-quantum-circuit-compilation/rules)

```bash
python qcc.py verify --data-root official --submission submissions/pilot --report submissions/pilot-verification.json
```

现有 `python algorithms/verify_official.py` 接受相同参数。提交根目录必须有 `invsqrt.kmb`、`dqi.kmb` 和 `dfthcsos/`，从 0 连续编号的 `angle_k_*.kmb` 与 `submission.npz` 直接放在 `dfthcsos/` 下。每个电路可用 `.kmx` 代替 `.kmb`。NPZ 需包含 `U`、`W`、`H2_I`、`H1_I`、`Hsym_lower`、`tree_edges` 六个键。Pilot 实际为 18 个成员，线路均为 KMB。

本地保管赛题数据、拟合检查点、完整电路、回执与 ZIP。仓库提供自研源码、合成测试、验证汇总和哈希。[Kickmix SDK](https://github.com/quantumlib/Qualtran/tree/main/kickmix) · [评分公式实现](algorithms/cost_model.py)

## 生成和回放逆平方根电路

这组命令保留历史 26 位定点联合拟合候选的复现入口。

```bash
python algorithms/invsqrt_circuit.py --integer-fit --fraction-bits 26 --output submissions/invsqrt-26.kmb
python experiments/audit_invsqrt.py submissions/invsqrt-26.kmb --integer-fit --fraction-bits 26 --all-inputs --repetitions 1 --output /tmp/invsqrt-26.json
```
