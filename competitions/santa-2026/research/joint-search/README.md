# Santa 2026 联合构造实验

本目录是研究分支的可选工具。生产 CLI、冻结内核、提交指针、模拟器均沿用原版本。
下列命令均从 `competitions/santa-2026/` 运行。需要 Python 3.10+、仓库的求解依赖、C++17 编译器和支持文件锁与硬链接的本地文件系统。

## 复现实验

输入是本地合法取得的官方 `data/puzzles.csv`。完整的阶段依赖、参数、预算和种子见 [stages.jsonl](stages.jsonl)。
`plan.py` 按依赖顺序打印命令。用新目录，避免覆盖既有结果。

```sh
python research/joint-search/plan.py --out experiments/repeat-blind blind > experiments/repeat-blind.sh
sh experiments/repeat-blind.sh
python src/verify.py data/puzzles.csv experiments/repeat-blind/blind.csv

python research/joint-search/plan.py --out experiments/repeat-mix mix0 > experiments/repeat-mix.sh
sh experiments/repeat-mix.sh
python src/verify.py data/puzzles.csv experiments/repeat-mix/mix0.csv
```

- 纯从零依赖只准备题面视图。V14 的 family 列是本实验的可选贪心开关，最大初值超过 32 时开启。没有使用 R06 的标签。对另外的独立搜索，按最大初值超过 40 和其余分作 242 题和 758 题。这是调参分组，不能据此认定真实生成家族。
- 如选取历史路线，`inputs.py` 从同仓库 `1e561ac8f5786839622d5e88d283fc207ee24539` 读取已归档的 142,224 步 CSV 和逐题来源，校验字节及回放。需要本地已有该 Git 对象。没有把总分对照值当成答案。
- `run.py` 以完整输入程序为可选起点，每题等长保留列表中较早者。原生进程按全局种子加题号 JSON 的 SHA-256 前八位取低 32 位，单独接收题面和可选输入图。它返回有序运算图，由 Python 指派寄存器。运行中断可用原命令继续，日志绑定脚本、程序、题目、工具二进制、选择范围、参数与环境指纹，指纹变化用新路径。已导出结果不重写。生产 CLI 沿用其独立的检查点约束。
- `choose.py` 支持带有显式题面子集的候选。验证每份候选完整覆盖相应子集，检查子集内容与全题一致，只有联合覆盖全部题目才输出。`select` 和 `choose` 均只做逐题择短。所有导出 CSV 都走 `src/verify.py` 独立回放。
- V14 内部分支含墙钟预算，工具链、平台、浮点与调度的差异都可能改变逐题结果。实际结果需以本次归档与哈希为准。实验二进制、日志、官方题面和检查点均保留在忽略目录。

## 方法

1. `cold` 和 `latent` 拒绝带答案的输入。前者在已付费字典上逆搜目标，商、余数都可作为未知量，并按寄存器生命周期代价改变选路。后者对多个目标拟合带小偏移的缩放乘积，从近似三角关系及近平方反推公共因子，再构造相邻倍增链。每个新增因子、比例和偏移都计费。可选内层图交换属于该次构造的预算。
2. `split` 切除一个节点及其独占祖先，禁止使用其后继，通过一至三步精确表和商余数递归搜索重接。扩展模式额外枚举带两个付费操作数的乘加。
3. `walk` 以加减乘除恒等式建立候选边，按引用发生和消失增量计费，带禁忌和退火。暂时无法排程的低成本图允许留在搜索中，最终必须通过完整调度和回放。
4. `allocate` 用拓扑交织动态规划和顶点移位降低峰值寄存器数。`recover.py` 只重生生产优化器已记录的较短但未能调度的候选，先核对生产检查点、逐题父程序与提议节点数。

## 测试

```sh
python src/algorithms/native/build.py
d=research/joint-search
tools=experiments/joint-native
python "$d/build.py" --out "$tools"
"$tools/check"
JOINT_TOOLS="$tools" python -m unittest discover -s "$d" -v
python "$d/build.py" --out "$tools/sanitize" --sanitize
"$tools/sanitize/check"
JOINT_TOOLS="$tools/sanitize" python -m unittest discover -s "$d" -v
```

## 后续搜索与审计

- `ladder` 在目标的商与余数上投票，动态规划恢复近似倍增序列，再变换公共因子的尺度、加入高频乘积。验证时所有参数都由初值运算得到。
- `refine` 对大整数保留多个需要共同付费的商与余数。除了规范余数，还试商附近的已知值，分别合成两侧再比较整条链。多启动使用不同小基底。
- `cascade` 随机切掉若干相连节点，对剩余值反复闭包。只要能经备选配方恢复全部目标，就可以重接多处依赖。一到两步的桥接也要付费。最终按真实可排程图择短。
- `ledger.py` 读取原始程序和各自的检查点，核查指纹、实际种子、参数、逐题相等和严格改善关系。每个被改变的程序都保留根来源与修改路径。节点内多启动和内层图优化计入构造预算，独立导出后的搜索单独记账。
- `audit.py` 在新目录生成独立求解与历史融合两份 CSV、逐题表、分阶段记录及汇总。生成时依次验证全部入选依赖并检查两份归档。只检查归档时无需中间文件。`replay.cjs` 直接加载仓库离线模拟器里的 BigInt 算术与 CSV 解析，不执行 UI 或网络请求。

以下为第一次双线达标的命令。阶段更长时用同一条 `batch.py` 命令续算。批处理只执行指定依赖，已完成的阶段先审计再跳过，正在运行的研究进程依靠文件锁衔接。它不创建系统定时任务。重复运行时请保留同一编译环境、二进制与输入，不要在任务运行时覆盖工具。

```sh
d=research/joint-search
o=experiments/joint-repeat
python src/algorithms/native/build.py
python "$d/build.py" --out "$o/tools"
python "$d/batch.py" "$o" mix2 --jobs 8
python "$d/audit.py" build "$o" "$o/report1" --solvers solvers1 --fresh fresh1 --historic history1 --best mix2
python "$d/audit.py" check "$o/report1" --submissions "$o/report1"
```

只请求 `fresh1` 等纯从零阶段时，`batch.py` 不会读取历史解。要求顺序复跑全部依赖时可用 `plan.py` 生成单独的 shell 脚本，保存脚本前请确认父目录存在。运行批处理需要在目标目录的 `tools/` 先编译本目录所需工具。
