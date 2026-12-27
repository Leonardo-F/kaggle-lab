# v60 中等长度题的等预算对照

选择 v56 长度为 75–149 的题，剔除上轮开发与留出，两组各自按仓库划分内的题号哈希取
32 题，[名单](cohorts.json)。两臂固定使用 v56，每题最多 10 CPU 秒，先比较合法
总步数，再按逐题严格取短保存副产物。原型至少赢两题且去掉最大收益题后仍净胜对照才扩留出。

v21.6 对照使用 320.1847 CPU 秒，[开发集](v60-ref-summary.json) 3,479 → 3,478。
唯一 [增量](v60-ref.csv) 为 scored_0071，110 → 109。合入后千题 **131,138**，
SHA-256 `543ec7dde25df88c41ac2316ad894d75eeb39ef9bdce537eb9a8156f75a6c82e`。
[Python](131138-python.json) · [BigInt](131138-bigint.json) · [逐题来源](131138-sources.csv)。
此步来自基准臂，不能归因于新机制。新候选距严格目标还差 139 步。

在赛题目录恢复，先按 [v58](../v58-input/report.md) 生成 v56 与对照二进制。

```sh
python research/v58-exchange/medium.py
python research/v58-exchange/run.py --groups docs/reports/v60-medium/cohorts.json --arm reference --time 10 --out experiments/v60-dev/ref
# 仅复原已验证成果时直接使用入库的差分，无需重复计时搜索
python research/v58-exchange/archive.py --out experiments/v60-ref-131138 docs/reports/v60-medium/v60-ref.csv
```

每个试验目录记录题目列表、输入及二进制指纹，时间截断可能改变搜索结果。
新试验使用全新目录，调用 `checkpoint.py 标签 试验目录 报告目录 [按顺序给出前序增量 CSV...]`
逐条比较，再提交整份候选双回放回执。后续将删除造成的依赖缺口作为导向，跨多个节点修复。
