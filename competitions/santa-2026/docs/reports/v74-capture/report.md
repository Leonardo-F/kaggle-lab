# v74 研究原型的最短程序交接检查

复查发现 `Engine::rebuildMove` 内部可能直接运行 `onState`，令当前费用和引擎最优
同时降低。如果外层仅在当前费用严格小于引擎最优时检查是否复制程序，内部已调度成功的
改进可能被漏收。该风险涉及 v66、v69、v70、v71 guide 及调用 guide 的 v72/v73。
此前已完成的分数均为真实导出和双回放结果，无法从旧计数推断有多少合法短解未导出，
也不对这些记录追记降分。

[公共研究出口](../../../research/v58-exchange/common.hpp)增加独立检查，
在程序非空、严格更短、原题精确回放通过时复制底层最优。[guide](../../../research/v68-short/guide.cpp)
内部也检查交接，以覆盖嵌套调用。重现历史计时版本可用修复前的 `3d2953b`。
没有更改生产源码、第三方快照或旧 CSV。

[回归样例](../../../research/v68-short/incumbent.cpp)用初值 2、3，目标 31，
限制 100，48 寄存器。初版样例 5、10、30、31 无法从初值一步补出最后的 31，
已改为 5、6、25、31。原程序 5 步，引擎先调度成功 4 步后当前费用与引擎最优相同，
旧判断会跳过。新检查实际导出 4 步，Python / BigInt 一致，重复、等长、无效程序均未替换。
该检查没有计入官方千题成绩，仍为 131,131。

```sh
sh research/v58-exchange/build.sh reference
sh research/v68-short/build.sh incumbent
python research/v58-exchange/smoke.py incumbent
```
