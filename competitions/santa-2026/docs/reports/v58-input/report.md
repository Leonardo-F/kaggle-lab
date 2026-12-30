# v58 输入冻结与对照设计

2026-12-27 UTC，研究分支从 `b673a9e` 接续。起点是本机既有 v56 合并解 **131,139**，
严格低于 131,000 还需 140 步。下表均为本地 1,000 题 Python 与独立模拟器 BigInt 实际重放结果，
两边总步数、题数、最长程序（290）、题面与 CSV 哈希一致。无 Kaggle 提交。

|研究候选|本地路径（experiments/ 下）|相对上版|回放与完整 SHA-256|
|---|---|---|---|
|v53 131,151|v53-time-scaling/out.csv|3 题 −4|[Python](v53.python.json) · [BigInt](v53.bigint.json)|
|v54 131,145|v54-fstart-r27/merged.csv|5 题 −6|[Python](v54.python.json) · [BigInt](v54.bigint.json)|
|v56 131,139|v56-fstart-v19/merged.csv|5 题 −6|[Python](v56.python.json) · [BigInt](v56.bigint.json)|

- 官方 `data/puzzles.csv` 与 `src/algorithms/splits.json` 一致，SHA-256 为
  `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`。
- v56 SHA-256 为 `cb7b4aba0556df8e5696ff20c935f6a4f96b7bc6ca3b795d80f072c72817481a`。
  [逐题来源](sources.csv) 自入库 v49 131,155 逐次比较原始程序，等长未换。v57-fline-seed2
  仅有 250 条本地结果，与 v56 比较无更短程序，未续跑。旧实验文件保留。
- 从赛题根目录运行以下命令，仅使用入库基线和 13 行自产差分即可逐字节恢复，无需旧二进制、
  旧实验目录或重跑退火。产物放在被忽略的 experiments/ 下。研究候选不改正式指针。

```sh
python research/v58-exchange/archive.py
python research/v58-exchange/cohorts.py
sh research/v58-exchange/build.sh reference
experiments/v58-tools/reference --self-test
```

## 下一步

v53 时长对照收益低，v55 两父直接替换无胜，v29 仅增加一两个新值也无胜。改为先对其他根
枚举多步等长改写，再将可达的新中间值作为备选操作数，联合构造更短目标，检查兼容性、
无环性与寄存器。在上限位宽 60–64 的题里，v56 有 254 个目标独占 7–8 步（按原图计）。
[分组](cohorts.json) 取长度至少 120 且存在独占至少 4 步目标的题，按仓库 dev、holdout
分别在 40、50、60 位档各取至多 8 题，优先最大独占步数，其次题号哈希。留出只针对本次机制。
与相同 v56 输入的 v21.6 单线程 multi-temp 对照，先用每题同为 5 CPU 秒上限，
仅计合法程序的净省步。开发集至少两道胜题且去掉最大收益题后仍净胜再用留出集复核，
未出现信号就改变机制。CPU 计时存在单次操作尾差，报告实际消耗。
