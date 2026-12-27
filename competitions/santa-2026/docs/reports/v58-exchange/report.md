# v58 等长交换联合求值未过开发集

起点及分组见[输入冻结](../v58-input/report.md)。每题 5 CPU 秒上限，单线程，8 题并发，
固定 20261270，使用独立进程的 wait4 计入加载和退出开销。下表输出均通过子集双回放。

|臂|24 题步数|胜题|实际 CPU 秒|证据|
|---|---:|---:|---:|---|
|v21.6 multi-temp|4,894|0|122.0208|[逐题](ref-ledger.csv) · [回放](ref-summary.json)|
|联合交换|4,894|0|69.3094|[逐题](neutral-ledger.csv) · [回放](neutral-summary.json)|

按原程序引用计数递归删除失去全部用途的父节点。对各根枚举两步和三步等长推导，
将新增中间值连同必须同步换掉的旧节点、保留的叶子与依赖一起存入操作数表。
跨根组合时按集合并集核算净成本，并检查依赖冲突。再尝试四步双分支推导。
需要严格缩短才进入完整闭包及寄存器调度检查。每个值只留首个产生式，搜索有截断，
没有穷举所有等长改写。沿用 [v21 的授权和来源](../../../research/v21/NOTICE.md)
所列未改动的算术、解析与调度部件，联合交换为本仓库原型。

[计数](diagnostic.csv)中操作数由 4,970 个增加到 6,719 个，61,920,919 次候选检查
（含重复和冲突项），5,470 次符合保守条件且等长，严格缩短 0 次。
短题枚举提前完成，长题会在时限截断。未过两题净胜门槛，留出未跑，保持 **131,139**。
下一步用更深的两侧表达式匹配，直接检查五至六步替代能否缩短长链。

在赛题目录执行，原始日志、题面子集与二进制只存本地。重做计时实验请指定新输出目录。

```sh
python research/v58-exchange/archive.py
sh research/v58-exchange/build.sh reference
sh research/v58-exchange/build.sh
python research/v58-exchange/run.py --arm reference --out experiments/v58-dev/ref
python research/v58-exchange/run.py --out experiments/v58-dev/neutral
```
