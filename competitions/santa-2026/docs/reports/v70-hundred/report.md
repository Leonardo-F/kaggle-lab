# v70 短程序三臂补齐 100 题，合并得到 131,133

接续 [v69](../v69-rolling/report.md) 已验证的 131,134。先前的 40 题是初筛，
本次依照用户要求用原组加 60 题做同预算对比。三臂均在同一个
[131,136](../../../submissions/joint-best-per-puzzle-score-131136.csv) 上运行。
[分组代码](../../../research/v68-short/hundred.py)从 v68 余下题号的固定次序取
未在 v58、v60、v63 开发和留出名单出现的前 60 题。保留 v68 独立留出 40 题，
[完整名单](groups.json)里另有余下 93 题。该 100 题组专用于短程序，
与生产 [splits.json](../../../src/algorithms/splits.json) 的 dev 重叠 9 题、holdout 重叠 4 题。
后续通用原型另测生产名单，分开报告。

[合并程序](../../../research/v68-short/combine.py)逐题核对原输入、题面、输出字节哈希、
二进制、预算和随机种子，验证两批编号互斥且并集正好是指定 100 题。
每臂两次子集回放及完整 100 题 Python、BigInt 回放均通过。每题单线程 15 CPU 秒，
9 并发。只比较合法调度后的指令数。

|方法|前 40 题|后 60 题|合计（基线 9,336）|CPU 秒|唯一缩短|
|---|---:|---:|---:|---:|---|
|[v21.6 对照](v70-reference-summary.json)|3,885|5,450|9,335|1,500.5334|[0749，85 → 84](v70-reference-ledger.csv)|
|[v69 多轨迹交换](v70-rolling-summary.json)|3,885|5,450|9,335|1,500.4534|[0142，112 → 111](v70-rolling-ledger.csv)|
|[v70 连续替换](v70-spin-summary.json)|3,886|5,449|9,335|1,500.6167|[0812，99 → 98](v70-spin-ledger.csv)|

[spin.cpp](../../../research/v68-short/spin.cpp)从当前依赖图中找只有一个使用者的中间值，
重新组合它和使用者的三个叶子，检验加减乘整除关系。另从不依赖旧路径的部分逆推替代项，
在实际删去旧节点前检查新值与使用者都可达，并用短期禁忌抑制往返。穿插 v63 逆向换元及
v21 单次重建。各臂同分，胜题不同，没有稳定优势，不跑此组留出或扩样。

已合入前两臂的胜题，本次只新增 [0812](v70-spin.csv)。短程序组逐题混合为 9,333。
完整 [千题 CSV](../../../submissions/joint-best-per-puzzle-score-131133.csv)
**131,133**，距严格低于 131,000 还需 134 步。最长 290。
SHA-256 `bf6d2bad97b9ddd33264da4a1a0cd54299899a7546e3cc043e3382bd713e6c8c`。
[逐题来源](131133-sources.csv) · [Python](131133-python.json) · [BigInt](131133-bigint.json)。
正式指针和默认求解器未改，未代提交。

## 复现与接续

赛题根目录中，仅前两行即可恢复完整 CSV 并比较字节。搜索按 CPU 时间截断，
重测时最终步数可能有差异。已有两批完整实验时只需执行合并程序。

```sh
python research/v58-exchange/archive.py --out experiments/v70-recovered docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv
cmp experiments/v70-recovered/score-131133.csv submissions/joint-best-per-puzzle-score-131133.csv
python research/v68-short/hundred.py
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh rolling
sh research/v68-short/build.sh spin
for arm in reference rolling spin; do
  for part in first extra; do
    python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131136.csv --groups docs/reports/v70-hundred/groups.json --split "$part" --time 15 --jobs 9 --arm "$arm" --out "experiments/v70-repro/$part-$arm"
  done
  python research/v68-short/combine.py "$arm" "experiments/v70-repro/first-$arm" "experiments/v70-repro/extra-$arm" "experiments/v70-repro/all-$arm"
done
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm reference --out experiments/v71/dev-reference
```
