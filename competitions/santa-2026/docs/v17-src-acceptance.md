# V17 多根重接生产接入（工程验收）

基线 `6f9c2ab`，仅在 `research/santa-roadmap` 修改。原 [V17 研究](v17-2026-12-19.md) 的 53 轮、参数、失败与历史证据保持不变；本次没有重做或继续该研究，也未启动 V18。显式可选接入不要求先证明比 r22 有同预算净收益。

## 实现契约

- [graph_solver.py](../src/graph_solver.py) 新增 `--mode optimize --strategy reconnect-multi`；默认 V12 独立求解与 r22 优化保持不变。禁止 hybrid 使用该策略，避免隐含混合路线。输入可带多个显式候选，先择最短合法输入，等长留先项。
- [reconnect.py](../src/algorithms/reconnect.py) 迁移研究 runner 的图协议及种子派生：全局种子 + SHA-256(JSON 编码题号含引号) 前 8 个十六进制位，取低 32 位。冻结单轮 `2600 17 15 5 2 9 520`，seed 604731（原 R32），允许显式 trials/seed，其他六个参数不开放扫描。CLI 的通用 config 仍含 pair_budget 字段，但该策略不使用它，显式传参会拒绝。
- [原生内核](../src/algorithms/native/reconnect_multi.cpp) 与研究版本逐字节相同，连同七份必要头文件（reconnect_multi/refine/beam/shelf/network/walk/arrange）由标准 native build 编译；没有引入研究批处理、两个近似副本或第三方答案。头文件、编译产物与配置纳入缓存/断点指纹。显式 r22 优化仍不要求原生编译。
- C++ 给出图候选，Python `cone_graph.schedule` 安排物理寄存器后内部回放。只有合法严格更短才接受；原生超时（单题 1800 秒，与研究一致）、退出异常、非法图、不可调度、回放失败保留原最佳输入，分别计数。成功调度但不更短也保持原样。输出再次由独立 `verify.py` 核验，完整后原子导出；checkpoint 保留每题统计和来源，CLI 汇总融合收益与搜索收益。native wins 是内部搜索事件，不等于最终改善题数。
- 网页仍使用 JS 教学求解器与可导入 CSV 回放；V17 F/H 用会话内自定义标签。保持原生代码和浏览器解法分离，原默认 V12 回放槽位及 latest.json 不改。

## 本次实测

环境：Linux、GCC 14.2.0、Python 3.12.16、NumPy 2.3.5、SciPy 1.17.0、Node 24.24.0。官方题面 SHA-256 与冻结千题一致。原生 15 个内核正式构建通过。机器可读 [验收记录](reports/v17-src-acceptance.json) 包含逐题指标、回放哈希、内核及头文件哈希。

| 工程检查 | 输入 → 输出 | 改善 / 持平 / 退步 | 合法性 |
| --- | ---: | ---: | --- |
| 12 道确定性官方样本，F0 单轮完整冻结预算，4 jobs | 2,414 → 2,376（−38） | 9 / 3 / 0 | Python + BigInt 12/12 |
| H 当前逐题最佳，千题 1 trial 冒烟，4 jobs | 132,487 → 132,487 | 0 / 1,000 / 0 | Python + BigInt 1,000/1,000，输出字节相同 |
| 只有 src 的隔离目录，同一已验原生缓存，12 题 1 trial | 2,414 → 2,414 | 0 / 12 / 0 | CLI 独立 Python 回放 12/12 |

完整冻结预算样本和千题冒烟均零原生错误、超时、不可调度、回放失败或回退。另在同 12 题、1 trial 下将生产适配层与研究 `run.compute` 对照（共同使用同一冻结二进制），12/12 输出程序逐题相同；这不是完整 53 轮结果的重新生成。

- Python 回归：133 项通过（除 `test_native_build.py` 的多次冷编译测试外全部 Santa 单元测试；首次发现旧内核数断言仍为 14，已更新为 15 并重新通过）。包括 5 项 V17 策略测试和现有 r22、checkpoint、solver、exchange、报告等测试。
- Node 回放 8 项、Web 构建回归 17 项通过；互动报告及统一离线模拟器构建检查通过，332 处本地链接与 15 处固定旧归档链接核对存在，显式刷新生产源码 fingerprint，保留原回放槽位。
- 未运行千题 2600 trial 全量优化、同 CPU 的 r22 比较、macOS 构建、浏览器 Playwright 人工/自动交互或全部冷编译缓存重复测试。这是接入验收，不宣称算法净胜、独立裸分刷新或 Kaggle 提交。没有更新 132,487 归档。

## 复现（从比赛目录）

常用命令见 [README](../README.md)。复核千题接口时：

```sh
python src/graph_solver.py data/puzzles.csv --mode optimize --strategy reconnect-multi \
  --baseline submissions/joint-best-per-puzzle-score-132487.csv --trials 1 --jobs 4 \
  --output experiments/v17-full-smoke.csv
python src/verify.py data/puzzles.csv experiments/v17-full-smoke.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v17-full-smoke.csv
```

冻结预算 12 题抽样是纯接口验收，不是 V18 开发集。用独立 F0 作为父解（恢复历史原件，不将旧文件重新放入 submissions）：

```sh
mkdir -p experiments/v17-accept
git show 12c4f21:competitions/santa-2026/submissions/joint-fresh-score-137137.csv > experiments/v17-accept/f0.csv
python - <<'PY'
import csv, hashlib
from pathlib import Path
out = Path('experiments/v17-accept')
for source, target in [(Path('data/puzzles.csv'), out/'p12.csv'), (out/'f0.csv', out/'f12.csv')]:
    with source.open(newline='') as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    if target.name == 'p12.csv':
        ids = set(sorted((r['id'] for r in rows), key=lambda k: hashlib.sha256(k.encode()).digest())[:12])
    else:
        with (out/'p12.csv').open() as f:
            ids = {r['id'] for r in csv.DictReader(f)}
    with target.open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(r for r in rows if r['id'] in ids)
PY
python src/graph_solver.py experiments/v17-accept/p12.csv --mode optimize --strategy reconnect-multi \
  --baseline experiments/v17-accept/f12.csv --jobs 4 \
  --checkpoint experiments/v17-accept/run.sqlite --output experiments/v17-accept/out.csv
python src/verify.py experiments/v17-accept/p12.csv experiments/v17-accept/out.csv
node research/joint-search/replay.cjs experiments/v17-accept/p12.csv experiments/v17-accept/out.csv
```

不同编译器/平台可能得到不同合法搜索结果；复现验收先看逐题不退步、双回放、参数和哈希，而不是要求跨平台步数完全一致。

下一步仅按 [V18 计划](roadmap/v18-plan.md) 先研究裸分 R，不扫描 V17 种子。
