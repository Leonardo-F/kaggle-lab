# V18 同前缀双目标联合构造

仅研究构建，生产源码不改。以 `cef35dd` 的显式右先 V18 为对照。

## 与已做的实验的区别

- [旧 Joint](../joint-search/README.md)（以及原生 Products/Ladder）在完整题面拟合近似缩放乘积、公共因子、商余数和倍增链，把推断出的提示值依次加入字典；旧研究还包含独立程序生成后的图重接、walk、删点和融合。本轮不使用这些后处理。
- [V18 原始组合](../../src/algorithms/raw_v18.py) 用 Bloom 从题面提议至多两个可连接 2–3 目标的枢纽，作为附加目标加入 raw 构造器的题面并在整题候选间择短。A/B 都原样保留该组合及其顺序。此处不再提议额外枢纽。
- [上轮原目标依赖锥](../v18-cone-count/README.md) 在逐目标选择时用不同中间值数量替换局部候选；本轮不替换任何单目标评分、噪声或剪枝。

本原型只改 Builder/Orchard 的**提交块**。在固定原排序中找到首个目标，并寻找同一待办阶段中下一个尚未被首个计划生成的原目标（无适合对象则照旧）。两个目标各使用原 InverseBeam/Refine 参数、同一已付费字典及寿命价格，收集各自已评分的四组最短不同输出值集合和原胜者，不为备选增加 beam 或 refine 调用。每对计划按顺序取并集，同值保留首配方并验证依赖，删除该待提交小块中无关两个目标/其他已生成题面目标的配方。不允许丢失原胜者联合块已生成的任何题面目标。原胜者的并集优先作为联合上界；只有备选并集严格更短且确实存在新生成的共同非原目标中间值时才替换。平局保留旧上界，然后一次提交该块。不改固定提示阶段的目标来源。

如果原胜者并集合法但没有共享新中间值，仍一次提交两目标；这是预先冻结的并行构造对照，不退回重新求解第二目标以避免额外 beam 调用。若合并本身失败，保留首目标。第二目标没有利用第一个目标新建的字典（只能通过两路径的并集共享）。这既是本机制的区别，也可能造成明显损失；最终步数需通过原调度判定。B 的随机流随提交轨迹变化，观察到的 A/B 差异是整个构造块机制的差异，不是共享单因素的独立因果估计。

## 复现

在赛题根目录运行，官方输入保持本地，不提交入 Git。

```sh
d=research/v18-joint-pair
o=experiments/v18-joint-pair-repeat
python "$d/freeze_cohort.py" data/puzzles.csv /tmp/santa-joint-pair-freeze.json
cmp /tmp/santa-joint-pair-freeze.json "$d/freeze.json"
g++ -O3 -std=c++17 -I"$d" -Isrc/algorithms/native -o /tmp/santa-pair-test "$d/test_pair.cpp"
/tmp/santa-pair-test
python research/v18-cone-count/build.py plain "$o/plain" --bloom
python "$d/build_pair.py" "$o/build"
python "$d/run.py" --puzzles data/puzzles.csv --build "$o/build" \
  --bloom "$o/plain/bloom" --phase dev --out "$o/dev"
# 只有 dev 的 summary.passed 为 true 且同一实现/二进制/冻结清单哈希时才能复核：
python "$d/run.py" --puzzles data/puzzles.csv --build "$o/build" \
  --bloom "$o/plain/bloom" --phase check --dev "$o/dev" --out "$o/check"
```

`run.py` 先核对官方输入及工具指纹、三道诊断题的 raw 同一性（旧回执仅用于核对哈希，不作为求解输入），按冻结样本顺序交替 A/B。每臂独立选取 raw/hub1/hub12 的最短合法程序。每个原生构造尝试的旧 rescue 判定被旁记；后续 Python 调度落选也单独计数。每份选中 raw 与 R 导出均由 Python 独立验证器和仓库模拟器 BigInt 回放核对。实际共享指最终程序中同时落入至少两个原目标依赖锥的不同非初值、非原目标值，`retained` 更严格：B 胜出候选及其原生胜出尝试内，某次联合块记录的共享值在最终程序中仍处于该次两目标的两个依赖锥。共享值列表、联合块事件和逐尝试排程保留本地 records/logs；报告含逐题数量与哈希。冻结样本内的题面与实验程序 CSV 不纳入 Git。
