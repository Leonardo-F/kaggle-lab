# Google VQCC 深度研究 · 2026-12-12

起点是 `main` 的 `3bb9b4ace913b135390b4bbbe023699e885a3863`。V2.10 是稳定 Pilot，参赛者报告的 Kaggle 成绩为 **5.78100**。主线 V3.7 已有 **6.432109817661555** 的历史本地组合分。另恢复 V4.4 化学和 V5.1、V5.2 Invsqrt 归档。V4.4 的 B=219、12 位角量化小预算通过。V5.2 原版验证涵盖 3,133,452 个 x，每点一次。项目附带的三个 CSV 是寄存器算术题数据，Google VQCC 的输入和提交格式是 KMB/KMX 和 DFTHCSOS NPZ。

这一轮的版本比较、回执和 SHA-256 见 [结果账本](deep-research-20261212/results.json)。组合候选全部来自自有代码和历史自有检查点。Flouro 与 Goodpjw2008 的资料仅供研究对照。

| 组合 | Invsqrt 成本 | DQI 成本 | DFTHCSOS 成本 | 本地组合分 | Kaggle 公共分 |
| --- | ---: | ---: | ---: | ---: | ---: |
| V2.10 Pilot，历史记录 | 304,936.67 | 1.013400 万亿 | 28.0973 亿 | 5.81030 | 5.78100 |
| V3.7，历史记录 | 304,936.67 | 1.013400 万亿 | 20.7110 亿 | 6.43211 | — |
| V5.2 Invsqrt + V2.7 DQI + V4.4 化学，历史成本折算 | 289,090.71 | 1.013400 万亿 | 18.5700 亿 | 6.79008 | — |
| 本轮自有候选 | 258,237.05 | 0.996156 万亿 | 16.7307 亿 | **7.34171** | — |
| Flouro 原始公开组合，重新实跑 | 60,127.78 | 0.305040 万亿 | 2.44318 亿 | **33.62181** | 33.62172 |

本轮 Invsqrt 和公开参照各覆盖 200,540,928 次测量，均为零错误。DQI 各覆盖 102,400 次。化学自有候选在原始盐和实验额外盐下各覆盖 131,008 次，公开参照覆盖 78,016 次。相对同轮对照，三题成本分别下降 10.67%、2.15%、9.90%。化学仍是相对公开组合差距最大的子题，成本约为 6.85 倍。

## 三个固定规模的子任务

| 子题 | 验证的目标 | 最小化的成本 |
| --- | --- | --- |
| Invsqrt | 对 3,133,452 个 22 位合法输入施加 $e^{2\pi i/\sqrt{x}}$，恢复 x 和清理辅助位。固定点相位误差不超过相对容差 $2^{-24}$ | $Q(T_{\rm Toffoli}+T_T/4)$，其中 $T_T$ 含按剩余相位误差预算合成的细旋转 |
| DQI | 840 量子位 Reed–Solomon 综合征按半径 35 解码，对 49,140 位经典测量记录施加正确的符号相位 | $R(\varepsilon^+)Q^2 T_{\rm Toffoli}$，其中 $R=\ln 2/[-\ln(1/2+2\sqrt{\varepsilon^+})]$ |
| DFTHCSOS | 为 FeMoCo 加载 Givens 角，并用因式分解与角字重建一体、二体哈密顿量系数。两类 Frobenius 残差都须在 20 mHa 内 | $\sqrt{E_{\rm gap}(2\Lambda-E_{\rm gap})}\,T_{\rm total}Q_{\rm total}$，角加载单电路上限 128 位 |

Kaggle 在各 split 的三个任务上取 $\operatorname{GM}(J_i^{\rm ref}/J_i)$，每个 split 的盐值和参考成本由平台提供。相对误差最坏点与绝对余量最小点都影响 Invsqrt 诊断。DQI 的错误置信上界基于 $1-2^{-128}$ Clopper–Pearson，目前独立程序使用论文给出的权重分布和公开种子。化学中每批 $J\beta$ 个输出位在 Givens 旋转过程中常驻，所以最小的 ANGLE Toffoli 数可能对应较高整题成本。

Kickmix 在计算基上追踪位串和相位。HMR 消去已知布尔值时会引入依赖测量结果的符号相位，电路必须补偿它。独立验证检查相位、输入和工作位，并记录随机种子、资源计数和覆盖范围。[主办方论文](https://arxiv.org/html/2610.23832v2) · [官方计分 Notebook](https://www.kaggle.com/code/metric/google-quantum-ai-metric)

## Invsqrt · 在完整合法域上做等价化简

把每根量子线的计算基值表示为 3,133,452 位真值向量。对于 CCX，控制积恒零可以删除，积等于现有控制时可用 CX。目标线当前就等于控制积时，用 HMR 清零，再按测量位施加 CZ，精确还原条件相位。CSWAP 等价于对两个目标同时异或 $c(a\oplus b)$。这个掩码恒零或等于 $c$ 时也可化简。编译器遍历整个合法域得到这些结论，并在独立 SDK 模拟中重新执行写出的文件。

V5.2 的自有近似函数保留。Toffoli 从 3,274 降至 2,941，细旋转从 85 降至 74。量子线回收的消融仍占 74 位，说明峰值来自同一时刻保留的多个非零寄存器。公开 Flouro 线路是 36 位，分段表、整数平方根残差和定点除法能大幅改变空间布局。将微小角度参数进一步优化，无法移除这一倍以上的宽度差距。[公开 Invsqrt 与 DQI 结构剖析](https://github.com/nasir26/vqcc-kaggle/tree/581a2e3441ca1a8cb8bd6f0e8a7e09241bfe1ff9/notes/sources)

## DQI · 可验证的扩域张量与前置相位求解

把 GF(4096) 写成 GF(8) 上的四次扩域。两个三次多项式的乘积通过 6 个有限点与无穷远点插值。GF(8) 用二次多项式的 3 项对角积与 3 项 Karatsuba 交叉积，因此乘加用 42 个 CCX。对 GF(2^24) 使用 GF(16) 上 6 维表示，11 个插值点，每个 9 个 CCX，合计 99。原版用 45 和 135 个。两个张量对全部 144 + 576 个基向量对逐项匹配，继而在随机脏目标上各运行 4,096 次。编译器用可逆线性基变换让每个张量项直接异或到已有目标，额外辅助位为零。

端到端候选仍用 Pilot 的 Schur 提取和 Chien 扫描。完整独立预算中出现 1 个相位错误。同一抽样与模拟种子的对应批次也在冻结 Pilot 上出现 1 个相位错误。另有 4,096 次均匀覆盖重量 0–35 的压力测量，值和相位均零错误。压力分布的结果独立保存。

下一步重点在使用 Forney 分母的部分。独立验证了半次数预像的代数关系和后续可逆读出。特征二下写 $D=A^2+xB^2$，故 $D'=B^2$。对无重根 locator，扩展欧几里得给出 $UA+VB=1$。在根上 $A=\sqrt{x}B$，于是 $xU^2+V^2=1/D'$。令 $P=[\Omega(xU^2+V^2)]\bmod D$，每个根只需零测试和掩码内积。实际 Kickmix 原型完整扫描 4,095 个位置，每次用 45,045 个 Toffoli，覆盖 0–35 的全部权重。这个模块目前从经典计算提供 $P$，相干预处理尚未编译进提交线路。相位独立于解码值的计算是公开路线，参见 [Gu 等](https://arxiv.org/abs/2610.22367) 和 [公开结构剖析](https://github.com/nasir26/vqcc-kaggle/blob/581a2e3441ca1a8cb8bd6f0e8a7e09241bfe1ff9/notes/sources/syed_dqi_anatomy.md)。

## DFTHCSOS · 位平面、子空间和连续权重

每个角字 delta 的位平面是一张高低地址拆分的 GF(2) 矩阵。分出单变量项，双线性秩分解产生 $AB+CD$ 型项。用一次混合乘积 $(A+D)(C+B)$ 和域内线性校正实现两项。一元项通过 Möbius 变换生成布尔单项式系数。原地址位本身提供一次单项式，只为其余产品分配辅助位。此构造对任意输入字 $z$ 实现 $z\oplus\Delta(a)$。按位置穷举两组地址宽度与两种位序，冻结同一角表后实测 J=2、3、4。J=4 的角加载门数更少，J=3 的整题成本更低。J=1、5 在门数筛选中落后。

对同组的增强系数 $[W;H2_I]$ 做共同的正交旋转。增广 Gram 矩阵在约 $4.62\times10^{-14}$ 的误差内保持，二体张量、固定角表的一体矩阵及能隙随之保持。旋转把 LCU 的系数项从 450.502 降至 418.035。随后固定二体角表和权重，优化 identity offsets，并用新的本征向量重算 76 行一体角字。最终验证的 $\lambda_{\rm eff}=59.28924736$，一体和二体误差分别约 3.2774 和 19.3283 mHa。最小能隙额外预留 5 mHa，实际余量约 156.6 mHa。末段优化达到迭代上限，保留迭代中满足约束且代价最低的点。

公开 Flouro 33.62172 组合在 Starter Kit 上化学 PASS。用 Starter Kit 从实际线路恢复可达角字，再用自己的模拟器在同一张表上比较。146,280 次可达输入检查零错误，任意脏输出检查出现 128,574 次差异。这两项观察说明这套加载器依赖真实调用路径的输入字。论文式 (72) 给出任意 $z$ 的 XOR 形式。主办方对此差异的规则解释未核实，研究候选沿用任意 $z$ 的精确构造。Flouro NPZ 附带的静态角字有 1,246 项与模拟恢复值不同，评价能量和 XOR 时以编译线路恢复的真值为准。[Flouro 数据与 Apache-2.0 NOTICE](https://www.kaggle.com/datasets/aaronflouro/vqcc-33-62172-bundle) · [主办方 Starter Kit](https://www.kaggle.com/datasets/sohier/verifiable-circuit-compilation-starter-kit)

## 下界和真正限制

- Invsqrt 至少需 22 个输入位。精确域扫描能证明本轮化简等价，并给出局部无效控制。当前 74 位和公开 36 位的比较说明全局存储架构仍有大幅优化空间。没有推断全局最优线路。
- DQI 至少需 840 个综合征位。102,400 次零错误仍付出约 1.19 的重复开销。计算已把 GF(4096) 和 GF(2^24) 的乘加降到 42 和 99 项，未证明双线性秩最优。独立 readout 原型表明真正的大项是求根前能否低空间地完成相干预像。
- 固定高低地址划分的一个位平面，双线性秩 $r$ 需要至少 $\lceil r/2\rceil$ 个混合乘积才可形成那么大的交叉秩。这是对单层混合乘积模型的下界。V4.4 的 12 位角字普遍已占满这个模型的局部秩，所以编译层优化收敛到相近代价。主线 V3.7 的谱计算在 20 mHa 下给出无约束两体矩阵秩至少 290，未施加共享秩一基和角量化。公开方案的 7 位、1,219 个地址与低 $\Lambda$ 同时改善三个计分项。当前自有 2,047 地址和 12 位角字的差距主要来自分解与量化。

## 复现

在本赛题目录操作。环境为 Linux x86-64、Python 3.12.16、Kickmix 1.0.0、NumPy 2.3.5、SciPy 1.17.0。使用 [主办方 Starter Kit](https://www.kaggle.com/datasets/sohier/verifiable-circuit-compilation-starter-kit) 的公开包，并将包内 `starter_kit` 目录加到 `PYTHONPATH`。其 verifier 会按约定找到与 `starter_kit` 同级的 FeMoCo 积分和 fixed-shifts 文件。V5.2 KMX 与 V4.4 canonical NPZ 来自各自已保存的自有归档。具体输入哈希与结果见账本。

```bash
python -m pip install -r requirements.txt
mkdir -p local
export OPENBLAS_NUM_THREADS=2
export PYTHONPATH=/path/to/unpacked-kit/starter_kit
p=research/v4
python "$p/invsqrt_rewrite.py" /path/to/mix_0_0_0_3.kmx local/invsqrt.kmx local/invsqrt-rewrite.json
python "$p/phase_audit.py" local/invsqrt.kmx local/invsqrt-audit.json --shots 64 --workers 5
python "$p/dqi_tower.py" --report local/tensors.json --build local/dqi.kmb
python "$p/dqi_audit.py" local/dqi.kmb local/dqi-audit.json --workers 3
python "$p/dqi_preimage.py" local/dqi-preimage.json
g++ -O3 -std=c++17 -fPIC -shared algorithms/chemistry_research/gauge.cpp -o local/gauge.so
python "$p/chemistry_gauge.py" /path/to/chem219_12_canonical.npz local/gauged.npz local/gauge.json --library local/gauge.so
python "$p/chemistry_offsets.py" local/gauged.npz local/offset.npz local/offset.json
python "$p/angle.py" local/offset.npz local/angles.json --bits 12 --batch 3 --build local/dfthcsos
python "$PYTHONPATH/verifier/verify.py" FeMoCo76o113e local/dfthcsos
mkdir -p local/stage
cp local/invsqrt.kmx local/dqi.kmb local/stage/
cp -r local/dfthcsos local/stage/
python qcc.py pack --submission local/stage --output /path/to/submission.zip
python qcc.py check --submission /path/to/submission.zip
```

打包前把两个根电路和 `dfthcsos/` 复制到空的三题目录，再将该目录传给 `qcc.py pack`。DQI 独立审计支持同一参数与同一检查点续跑。按 256 次每批写入 JSONL 和校验种子，重跑读取已完成批次。独立 Invsqrt 相位审计可用 `--first`、`--last` 切分合法输入区间。比较分数需用全域最小相位余量及按测量次数加权的门数。

## 来源及剩余复跑

- 比赛数据下载 API 返回 401。已从公开渠道取得官方计分 Notebook、DFTHCSOS Starter Kit 及可读的公开组合。Starter Kit 的相关化学结果与 Flouro 提供的成本、V4.4 历史成本一致。Invsqrt 与 DQI 采用论文公式和 Kickmix 1.0.0 独立验证，官方默认保密盐与本地固定种子有别。公开榜首 35.60678 是查询时的公共榜快照，未找到该分数对应的可复跑源码。[Kaggle 榜单](https://www.kaggle.com/competitions/google-verifiable-quantum-circuit-compilation/leaderboard?tab=public)
- Flouro 公布的 33.62172 组合来自下载的公开数据。Goodpjw2008 V53 的 33.62285 和主线记录的 V53 历史三题复现是另一版本。这次采用 Flouro 一整套确切的三个组件实跑；主线 V53 数字用于历史对照。[Goodpjw2008 V53](https://www.kaggle.com/code/goodpjw2008/qcc-shorter-chemistry-loaders-lb-33-62285?scriptVersionId=377338471)
- 正赛另需比对两个原版竞争验证器和实际 Kaggle 分数。没有本轮 Kaggle 提交。现有结果优先保留在实验分支，稳定线维持原有发布入口。
