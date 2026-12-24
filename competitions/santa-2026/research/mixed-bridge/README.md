# 131,590 混合归档：独占分支双跳桥

本实验不再运行 V18 构造器。唯一输入程序为固定已回放的 `submissions/joint-best-per-puzzle-score-131590.csv`；历史 132,487 只作为逐题选样和历史压缩证据，不作为候选答案，也不读取公开榜单程序。

## 机制与边界

以现有程序的值 DAG 为固定图，找两个原目标，其各自独占上游非目标分支至少两节点，分支不相交、彼此非祖先，也不共享非初值直接父节点。把两个目标及其私人分支切断，计算保留原配方的无环已付费边界 K。对两个出口分别枚举与 K 中一个锚值组成一条四则运算时的反解，寻找同一个全新值 h。仅测试 h 无法由 K 一步新增、却可经另一个全新值 w 两步新增的情况。枚举合法的 w = a op b、h = w op c（a,b,c 为 K 的值），然后用 h 和边界锚恢复两个目标。每个 h 固定取首个可行二跳配方；按两分支原私有释放规模排序枚举目标对。同一基线图只选一个最佳可调度的严格较短结果。不修改原生产调度器：先原生 schedule，再必要时用原 rescue；Python 编译和回放把关。无合法候选时保留原程序。

旧 Joint 的 hub 算子在旧混合父解上尝试一步共享值、253 题没有收益；v21 multiExitConeMove 的二跳桥以随机选中的**旧公共父节点**作为出口来源，并用共享父下的剥离与值集合退火。本轮不同点是以确定性算术交集筛选来自两个互不共享旧父的私有目标分支，在固定原配方的边界上直接重接两条分支。不主张这是新算术恒等式，也不改变 v21 参数。B 将同样的 v21 用在桥接后的合法程序上，余下 CPU 预算相同。

## 复现

在赛题目录，提供官方原始 `data/puzzles.csv`，SHA 校验强制；以下输出新目录：

```sh
d=research/mixed-bridge
o=experiments/mixed-bridge-repeat
mkdir -p "$o/tools"
python "$d/profile.py" data/puzzles.csv "$o/profile.csv"
python "$d/freeze.py" "$o/profile.csv" "$o/freeze.json"
cmp "$o/freeze.json" "$d/freeze.json"
g++ -O3 -std=c++17 -Isrc/algorithms/native "$d/bridge.cpp" -o "$o/tools/bridge"
"$o/tools/bridge" --self-test
g++ -O3 -std=c++17 -fPIC -shared research/v21/reg_compiler.cpp -o "$o/tools/libreg_compiler.so"
g++ -O3 -std=c++20 research/v21/v21_triwalk_pro.cpp -L"$o/tools" -lreg_compiler '-Wl,-rpath,$ORIGIN' -o "$o/tools/v21"
"$o/tools/v21" --self-test
python "$d/run.py" --puzzles data/puzzles.csv --profile "$o/profile.csv" --tools "$o/tools" --phase dev --out "$o/dev"
# Only if the sealed dev passed and the implementation/binaries are unchanged:
python "$d/run.py" --puzzles data/puzzles.csv --profile "$o/profile.csv" --tools "$o/tools" --phase check --dev "$o/dev" --out "$o/check"
```

CPU 目标每题每臂 10 秒（B 的桥接最多 3 秒，未用完返给 v21）；v21 内部计时从初始化后开始，所以留统一 12 秒硬限和实测 CPU 比例门槛。单进程、单线程、四题同时跑，按题交错 AB/BA。种子 20261225（与旧 pass5 一致、不扫种子），每题单独启动，v21 的题索引为 0，故不能声称复现旧 pass5 逐题随机流。全部输出必须独立 Python/BigInt 回放。实验停止门槛与冻结样本见 `freeze.json`。
