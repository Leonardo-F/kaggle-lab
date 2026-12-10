# 公开 V53 基准与化学审计

这里的 Public V53 指 Goodpjw2008 发布的组合方案。V3.9 研究包历史上独立复现的本地总分为 **33.57154766126134**，对应作者回执中的三个成本。作者的 Kaggle 公开成绩为 **33.62285**。两个结果各自使用对应的计分环境与验证记录。[固定版 notebook](https://www.kaggle.com/code/goodpjw2008/qcc-shorter-chemistry-loaders-lb-33-62285?scriptVersionId=377338471) · [Kaggle 官方计分](https://www.kaggle.com/competitions/google-verifiable-quantum-circuit-compilation)

| 子题 | V3.9 历史本地成本 | 历史验证范围 |
| --- | ---: | --- |
| Invsqrt | 60,127.786384860774 | 原版验证器，每个合法输入 64 次，共 200,540,928 次。 |
| DQI | 306,423,123,329.58777 | 400 批共 102,400 次，1 个值错误，0 个相位错误。用原版采样、Kickmix 模拟和成本函数重放分段线路，反应深度沿用作者回执作参考。 |
| DFTHCSOS | 244,309,440.86447397 | 原版验证器，1,219 个地址各 64 次，共 78,016 次。编译块的 \(Q=405\)，Toffoli 类门 12,872。 |

## 从本地文件复跑

在赛题目录运行。示例路径均指向持有者恢复的一体化交接包。原版数据、作者回执、参考 notebook、完整电路和拟合数组须由持有者提供。

~~~bash
kit=/path/to/official/starter_kit
public=/path/to/benchmark_inputs/public_v53
receipt=/path/to/benchmark_inputs/receipt.txt
python qcc.py benchmark check --submission "$public" --receipt "$receipt"
python qcc.py benchmark verify --task dfthcsos --data-root "$kit" \
  --submission "$public" --receipt "$receipt" > public-chemistry.json
python qcc.py benchmark verify --task invsqrt --max-workers 4 --data-root "$kit" \
  --submission "$public" --receipt "$receipt" > public-invsqrt.json
python qcc.py benchmark dqi-split --circuit "$public/dqi.kmb" --packets public-packets
python qcc.py benchmark dqi-verify --circuit "$public/dqi.kmb" --packets public-packets \
  --data-root "$kit" --checkpoint public-dqi.jsonl --workers 3 --report public-dqi.json
python qcc.py benchmark compare --submission "$public" --receipt "$receipt" \
  --report public-chemistry.json public-invsqrt.json public-dqi.json
~~~

`check` 用固定的作者回执 SHA-256 验证回执，再检查 18 个公开成员。 `verify` 直接执行本地官方 Invsqrt 与 DFTHCSOS 的路径入口，使用默认验证预算和盐值。化学样例所带 `angle_words` 为发布时的辅助字段。其评分仍由官方验证器从线路恢复角度字。分段 DQI 使用独立的输出目录与检查点，重跑同一命令可续跑，其结果保留分段验证标记。 `compare` 绑定报告中的电路或化学组合哈希、盐值及测量范围，并在三题报告齐全时计算几何均值。

## 化学结构与谱

~~~bash
v37=/path/to/base_offset_candidate.npz
python qcc.py benchmark structure --checkpoint "$public/dfthcsos/submission.npz" --bits 7
python qcc.py benchmark structure --checkpoint "$v37" --bits 11
python qcc.py benchmark dead-angles --checkpoint "$v37"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python qcc.py benchmark precision \
  --data-root "$kit" --checkpoint "$v37" --bits 11 --precisions 11 10 9 8 7
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python qcc.py benchmark spectrum --data-root "$kit"
~~~

`structure` 查看冻结角度、支持集、组内权重秩和结构零振幅。 `dead-angles` 在 V3.7 的相邻差分批次同时测算单比特扰动，输出编译器成对乘积的秩代理。历史审计有 16 个自由角度，对 176 个比特尝试未取得严格改善。 `precision` 保持权重不变，用官方数学函数评价最近偶数舍入。此前 11 位满足精度约束，10 至 7 位的直接舍入未满足。 `spectrum` 对原版位移后二体张量计算无约束半正定秩下界，历史上 20 mHa 的最低秩为 290，秩 289 残差约 20.187308 mHa，秩 290 约 19.858426 mHa。该下界不包含共享秩一基、角度量化、一体残差和电路成本。

## 来源

- V53 notebook 标注 Apache-2.0，并保留各上游文件的原条款。随研究包提供的 notebook SHA-256 为 `0f43e97289d4e5539a8aabe7a46ce01a95a08e58e93139f2483d4e9d63aa674c`。第 16 个单元用 Flouro 发布包的 15 个已编译加载器和固定表，应用离线求得的权重增量。Invsqrt 来自该包的 phase-repair 路线，DQI 来自 Konrad 的 `3fb3bafb`。Flouro 发布包的 SHA-256 前缀为 `8ad8ecbd`，随附作者回执的 SHA-256 为 `4f77fb8b485f7ab82855fc1ac677fd61a926dfe639697a5f68e0c6aca705390c`。Flouro 与 Konrad 的许可归属依据 notebook credits，公开数据集附件的许可证正文未经独立核验。 [Goodpjw2008 notebook](https://www.kaggle.com/code/goodpjw2008/qcc-dqi-zero-test-cuts-lb-33-17067) · [Aaron Flouro 发布包](https://www.kaggle.com/datasets/aaronflouro/vqcc-33-62172-bundle) · [Konrad DQI](https://www.kaggle.com/datasets/konradbhopenottaken/qcc-light-mu-selector-dqi)
- V3.8 的早期线路复建分别使用了 Maoxin 的 Invsqrt、Elias T.-H. Shieh 的相位补丁及 Goodpjw2008 的 V48 固定加载程序。归档记录保留了原版 Invsqrt 的 200,540,928 次验证，以及 14 个旧加载器在合成入参上的 68,264 次检查。当前复跑入口使用明确的本地 V53 文件，旧 notebook 单元仅作为研究来源。 [Elias T.-H. Shieh](https://www.kaggle.com/code/b05204047elias/vqcc-33-40-sota-deferred-phase-repair?scriptVersionId=376499540) · [Maoxin](https://www.kaggle.com/code/maoxin123/qcc-33-328-36-qubit-invsqrt-at-60-566)
- Deep EDA V94 发布单元校验和重打包冻结产物，其加载器与 V53 相同，权重另有离线调整。Public Dataset Pipeline 解压预编译产物并重跑验证器。The Real $150K 选择和校验已发布线路，保存的当前验证记录复用了旧报告。 [Deep EDA](https://www.kaggle.com/code/evgendvorkin/google-quantum-ai-deep-eda-with-analogies) · [Public Dataset Pipeline](https://www.kaggle.com/code/heliosli/public-dataset-pipeline-v2-updated) · [The Real $150K](https://www.kaggle.com/code/manwithacat/the-real-150k-was-the-friends-we-made)
- 官方包中的 `kickmix/LICENSE.txt` 与 `verifiers/LICENSE.txt` 均为 Apache-2.0。官方公开计分页说明奖项的复现与许可要求。完整规则条款以赛题规则页为准。 [Kickmix 1.0.0](https://pypi.org/project/kickmix/1.0.0/) · [Kaggle 规则](https://www.kaggle.com/competitions/google-verifiable-quantum-circuit-compilation/rules)
