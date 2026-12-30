# v63 逆向求值和同预算对照各省一步

新窗口从 `b4c26a9` 的 v60 混合候选 **131,138** 接续。上次 v62 试验完成，结果无胜。
这次复核 v60 的 CSV 哈希、官方题面哈希和千题双回放。下文是本地千题指令数，
正式归档、默认版本不变。没有提交 Kaggle。

## 题组及方法

[分组脚本](../../../research/v63-search/groups.py)只读官方数值和 v60 长度。筛选初值
小于 50、最小目标不超过 23 位、中位数不超过 32 位、最大目标至少 32 位、目标至少
22 个、长度至少 80 的 211 题。排除 v58 和 v60 的开发、留出题后按题号哈希取开发及留出
各 32 题，[名单](groups.json)。选题方向参考仓库[公开数据说明](../../public-solution-notes.md)
中 Hillside 124,492 的题型与长度统计（仅用 id、family、steps 比较，程序不作输入）。
该组以较多乘法关系为特点。

两臂使用同一份 131,138，单线程每题 30 CPU 秒上限，9 并发，固定 20261270。
对照为 [v21.6](../../../research/v21/NOTICE.md) multi-temp。原型
[pivot.cpp](../../../research/v63-search/pivot.cpp) 挑一个临时可用的根，逐次试删支撑它的
1–4 个中间值，基于删后仍可达的操作数逆推新链。动态数对表只负责筛选，每个新值必须有
可执行的配方。使用短期禁忌、循环松弛和整组撤销，间插旧引擎单次重建。
沿用原引擎闭包、支持关系与调度。所有候选均在完整程序合法调度后计分。

|臂|32 题|CPU 秒|严格缩短|千题累计|双回放和来源|
|---|---:|---:|---|---:|---|
|[对照](v63-ref-summary.json)|3,361 → 3,360|960.1739|0295，108 → 107|131,137|[Python](131137-python.json) · [BigInt](131137-bigint.json) · [来源](131137-sources.csv)|
|[新原型](v63-pivot-summary.json)|3,361 → 3,360|960.1749|0787，98 → 97|131,136|[Python](131136-python.json) · [BigInt](131136-bigint.json) · [来源](131136-sources.csv)|

两者净差 0，胜题不同。没有稳定优势，不对这版原型扩样。逐题保留严格改善得 **131,136**，
[CSV](../../../submissions/joint-best-per-puzzle-score-131136.csv) SHA-256
`165c9badd1da80d4cea73ad1c8a6d4b524f29fc714747cc3517123b2433ceac9`，严格目标尚差 137 步。
下一步测改变多个可用根的策略，并将命中的算术路径单独记账。

## 复现

以下命令在赛题目录执行。CPU 截断会影响新搜索，已保存实际胜题的原始程序和逐题哈希。
只恢复千题成果可跳过计时搜索。

```sh
python research/v58-exchange/archive.py --out experiments/v60-ref-131138 docs/reports/v60-medium/v60-ref.csv
python research/v63-search/groups.py
sh research/v58-exchange/build.sh reference
sh research/v63-search/build.sh pivot
for arm in reference pivot; do
  python research/v58-exchange/run.py --parent experiments/v60-ref-131138/score-131138.csv \
    --groups docs/reports/v63-search/groups.json --arm "$arm" --time 30 --jobs 9 --out "experiments/v63/repro-$arm"
done
python research/v58-exchange/archive.py --out experiments/v63-pivot-131136 docs/reports/v60-medium/v60-ref.csv \
  docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv
```
