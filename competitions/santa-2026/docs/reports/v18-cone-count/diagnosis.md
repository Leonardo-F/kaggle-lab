# V18 云端基线：三道漂移题的受控因果定位

基点 0532296。官方题面 SHA-256 b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428；只取三个已出现漂移的见证，未运行上一轮复核集。原始生产三构造器依赖文件全部与旧 P1 冻结哈希一致，云端 GCC 14.2.0 / x86_64 与旧 Apple clang 21 / arm64 不同，但本轮不预先归因。历史程序从未用作求解输入。

## 第一次分叉在哪里

同一 GCC、输入、子种子、配置，分别让构造器与 rescue 中含两个 RNG 调用的实参表达式维持原状或显式右先/左先。全部其它调用顺序、调度、尝试数及 Bloom 均相同。N 表示原表达式，R 表示右先，L 表示左先（本节标签 RR/LR 等不是分数口径 R）。探针 NN 与 plain、RR 以及不带探针的 right 版原生图和程序哈希三题全部逐字相同。

| ID | 子种子 | 原/右先 raw | 只改构造 LR | 两处左先 LL | 只改 rescue RL | 首次 append 分叉（从1计） |
|---|---:|---:|---:|---:|---:|---:|
| scored_0312 | 3269184887 | 265 | 268 | 269 | 265 | 第30次 |
| scored_0681 | 1176936090 | 199 | 201 | 201 | 199 | 第20次 |
| scored_0027 | 1864071294 | 119 | 121 | 121 | 119 | 第8次 |

三个构造器 attempt 0 的第一笔有标签随机调用均立即分叉，RR 把同一 draw 分配给 noise，LR 分配给 pressure。首笔 RNG 前后 state 和 draw 完全相同，两个参数及后续 append 分叉；例如 0312 的首笔 draw 0.80423438159989613，两个版本构造参数分别 (pressure=0.76638671859504737, noise=0.66666766040793457) 和 (0.87892955097353542, 0.55249377248772913)，构造完成参数时 RNG state 仍相同。之后第一次不同的追加指令为 6143=4095+2048 vs 6145=4097+2048。见原始 [first-divergence.json](diagnosis/first-divergence.json)。

单改 rescue 中 dp.improve(trial,rng,1+rng(18),rng(5)==0)：
- 0312 首次 rescue 入口前构造完全相同，首笔 rescue 参数 draw 的标签 mode/block 互换，导致随后 attempt 1 的 append 和图改变。虽然最终长度仍 265，程序哈希不同（861ae2289bea… vs 62731b5f30f1…）。构造已左先时，进一步改 rescue 顺序使 268→269，才能精确匹配历史。
- 0681 在最后一次尝试出现同类 rescue draw 位置分叉，但获胜程序哈希不变；0027 未走到该双实参调用。
- 其余顺序（包括提示与构造候选选择）未修改；不宣称所有编译器差异都已消除。

## 历史归因：三个见证确切匹配，非千题复现

封存所有自行求解输出并双回放后，读取 P1 逐题长度及程序哈希。仅明确左先，不更换编译器，同一 GCC 上 **8/8 raw/hub1/hub12 候选的原历史程序 SHA-256 与种子全部匹配**；3/3 原始和最终 R 同时精确匹配：

| 题 | 旧 P1 raw / R | 云端原/右先 raw / R | 明确左先 raw / R | 左先候选哈希精确匹配 |
|---|---:|---:|---:|---:|
| 0312 | 269 / 267 | 265 / 264 | 269 / 267 | 2/2 |
| 0681 | 201 / 201 | 199 / 199 | 201 / 201 | 3/3 |
| 0027 | 121 / 121 | 119 / 119 | 121 / 121 | 3/3 |

[完整候选哈希、种子](diagnosis/historical-candidate-match.csv)、[raw 各模式](diagnosis/raw.json)、[完整组合指纹](diagnosis/fingerprints.json)。这是实参求值顺序足以在三道题上重建历史漂移的强证据；无法直接观察旧 Apple clang 运行的调用轨迹，也没有对其余 18 个漂移见证做复验，不能称整套历史 P1 已精确复现。

## 可复跑云端基线

实际运行 plain 一次与显式 right 两次，均从官方题面构造完整 raw/hub1/hub12；三个运行各候选原生图哈希、程序哈希、Bloom 提案及最终选择完全一致，且与上轮云端 A 三题的全部候选程序哈希一致。选 right 作为下一原型的本地 A，明确保持上一轮云端入口的行为，而 left 仅作为历史兼容的诊断对照；两个口径不混算。

两次 right 的 CSV SHA-256 均相同：
- raw: 7e85299c134172257ce3f610d0a0888b576d02e23c7ce55c51368fa3182fd7bd。
- R: 8dd844930a2177d6e05cbbc7eec65ffe9f81cf0bbd9882a05ec75e5cb760622a。
- plain、right_1、right_2、left_counterfactual 各两份 CSV 均通过 Python/BigInt 3/3 双回放。

[复现入口](../../../research/v18-cone-count/README.md)；[工具链、构建参数和种子配置](diagnosis/metadata.json)、[汇总](diagnosis/summary.json)、[历史比较](diagnosis/comparison.json)、[封存](diagnosis/sealed.json)、[本地证据指纹清单](diagnosis/evidence.json)。原始题面和程序 CSV、逐条探针日志不上传仓库。
