# v71 固定开发集 100 题，千题 131,133 → 131,132

从已入库 [v70](../v70-hundred/report.md) 的 131,133 程序接续。试验名单固定为
[生产分层](../../../src/algorithms/splits.json)的 `dev` 全 100 题，
不与 v70 的 100 道短程序合并计分。后续同组原型全部复用相同对照及 131,133 输入，
更新千题 CSV 时再与每个现任程序比较，等长不换。开发和留出互斥。
本轮把多题净胜并且去掉最大一项后仍占优作为稳定信号。

## 对照

[v21.6 multi-temp](../../../research/v21/NOTICE.md)，每题单进程单线程，15 CPU 秒参数，
9 并发。实测 1,503.9669 CPU 秒，最长 0218 为 18.17019 秒，包含引擎停止检查之间的
工作，未把参数值当作精确耗时。[100 题双回放](v71-ref-summary.json) 13,013 → 13,012，
[逐题](v71-ref-ledger.csv)中只有 0157 从 156 步降至 155 步。
[纳入的差分](v71-ref.csv)，[运行哈希](v71-ref-run.json)。

千题 [Python](131132-python.json) 和 [BigInt](131132-bigint.json)
各 1,000/1,000，合计 **131,132**，距目标还需 133 步。
[逐题来源](131132-sources.csv)。CSV SHA-256
`0d39dfb15f45951c75f048c464996bfcc82ac4a3d17e01f14b6564352964c16d`。
下一步测缓存短算式并对阻塞删除的使用者补充支撑的方案。

## 复现

从赛题目录执行。前一行从完整差分链精确恢复演进成果，计时搜索仅用于另行重测。

```sh
python research/v58-exchange/archive.py --out experiments/v71-ref-131132 docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv
sh research/v58-exchange/build.sh reference
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm reference --out experiments/v71/repro-reference
```

## 在阻塞处补一条支撑，131,132 → 131,131

[guide.cpp](../../../research/v68-short/guide.cpp)缓存最多三条可用的算术关系，
使用前复核两端槽位的值和当前总数。尝试替换父节点时，若有一个使用者仍需要旧值，
就为它逆推另一个独立支撑，两个新节点一起接受或一起撤销。
对近期换出的值做短期禁忌，穿插 v63 逆推及 v21 重建。204,944,293 次查询，
116,408,309 次复用缓存。在 1,748,988 次尝试补支撑中成功 51,522 次。

[100 题](v71-guide-ledger.csv)共 1,501.2146 CPU 秒，[双回放](v71-guide-summary.json)
13,013 → 13,012，只有 [0370](v71-guide.csv) 从 270 降到 269。和对照各省一步，
各有一胜一负，另外 98 题持平，未扩样。0370 涉及换出 33 个、换入 32 个值，
包括低位公共操作数和高位表达式重排，不能把改善单独归因于补支撑。
下一步试验只优化前段共用的中间值，把后续需要的所有输入都设为必要输出。

加上 0157，千题总步数 **131,131**，[Python](131131-python.json) 和
[BigInt](131131-bigint.json) 都通过 1,000 题。[逐题来源](131131-sources.csv)。
SHA-256 `b238d4c67bda9dd06d961ce2a5d424f49c5819bd6b1dfd3d023e92034fcc0cbc`。

```sh
sh research/v68-short/build.sh guide
python research/v58-exchange/run.py --parent submissions/joint-best-per-puzzle-score-131133.csv --groups src/algorithms/splits.json --time 15 --jobs 9 --arm guide --out experiments/v71/repro-guide
python research/v58-exchange/archive.py --out experiments/v71-guide-131131 docs/reports/v60-medium/v60-ref.csv docs/reports/v63-search/v63-ref.csv docs/reports/v63-search/v63-pivot.csv docs/reports/v68-short/v68-ref.csv docs/reports/v69-rolling/v69-rolling.csv docs/reports/v70-hundred/v70-spin.csv docs/reports/v71-standard/v71-ref.csv docs/reports/v71-standard/v71-guide.csv
```
