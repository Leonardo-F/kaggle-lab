# 统一离线模拟器构建

下载 [simulators.html](../simulators.html) 到本地后，用浏览器打开并选择赛题。页面将两个赛题原始离线 HTML 完整嵌入，首次切换时载入；不需要启动服务器或联网。原始赛题页面仍可单独使用。

- 正方形装箱使用 `competitions/squares-in-squares/simulator/SquarePackingStudio-standalone.html`，包含已认证的布局数据。该页面通过 `competitions/squares-in-squares/simulator/build_standalone.py` 从赛题源码和当前认证 CSV 生成。
- Santa 原始页面位于 `competitions/santa-2026/src/simulator.html`。自定义题由网页内置的 JavaScript 求解，Python 独立算法的输出可导入页面回放。
- Google 量子赛题目前没有网页模拟器；请使用该赛题 README 中的命令行入口。

## 更新

修改装箱模拟器源码、认证结果或布局后先生成装箱单文件，然后更新统一文件：

```bash
python competitions/squares-in-squares/simulator/build_standalone.py
python web/build/build.py
python -m unittest discover -s web/tests -p 'test_*.py' -v
```

修改 Santa 原始 HTML 后运行后两条命令。CI 会检查嵌入内容是否是当前版本；修改了原始 HTML 却没更新统一文件时，检查会失败。

## Santa 独立版本回放与审核

在 Santa 页导入官方题目 CSV 与相应槽位的版本程序 CSV。导入文件时会显示该 CSV 的总指令数、覆盖题数、未知题号、无法解析的程序和未提供程序的题数；选同一题号可比较各版本的实际步数、合法性和计算图规模（唯一中间值、共享值、重算步），查看逐步寄存器状态，并复制当前程序 JSON。文件读取与 BigInt 回放在本地完成。

V1–V14、V15 RC1/R21/R22-dev 和历史融合为内置回放槽位，默认选中当前命令行版本 V12。V11–V14、V15 研究和历史融合槽位起初为空，导入各自的本地 CSV 后可回放。V10 的 164,306 步 CSV 已从工作树清理，可从 Git 提交 `12c4f21` 恢复后导入；当前唯一维护归档为 V17 历史融合 132,487 步，可用自定义标签回放。实际运行与恢复命令见 [Santa README](../../competitions/santa-2026/README.md)。冻结研究、逐题合并等结果可使用**会话内**自定义标签（1–40 字符、不能与已有标签重复）。自定义槽位可移除，数据不保存、不上传。自定义题的即时求解使用内嵌的 JavaScript 教学实现。

`santa-review.json` 是人工审核记录，分两部分：

- `solver.current_version` 与 `solver.source_sha256`：当前 CLI 发布标识，以及 `graph_solver.py`、`checkpoint.py`、`verify.py` 和 `algorithms/` 下全部生产源码（`.py`、原生 `.cpp`、兼容头与 `native/build.py`）的真实 SHA-256。版本号只从 `algorithms/solver.py` 的 `SOLVER_VERSION` 静态读取，不执行求解器，也不要求先编译原生内核。
- `independent_replay.versions`：CSV 回放槽位（当前含 V1–V14、V15 研究和历史融合，默认 V12），必须与模拟器 `data-versions` 完全一致；不根据文件名推断。槽位保留不等于仓库附带该版本的 CSV（V11–V14、新研究和历史融合槽位初始为空）。

修改 Santa 求解入口、验证器或算法模块后，先重放/核对受影响的历史 CSV，运行测试，再显式刷新审核：

```bash
node --test competitions/santa-2026/tests/test_replay.cjs
python -m unittest discover -s competitions/santa-2026/tests -v
python web/build/build.py --refresh-santa-review   # 只更新源码指纹，保留回放槽位
python web/build/build.py
python web/build/build.py --check
```

普通 `build` 和 `--check` 不会接受新指纹，也不会自动改写 `santa-review.json`；源码增删改、版本常量与审核不一致、槽位列表与模拟器不一致时都会失败。最佳成绩不在这里重复记录，以 `competitions/santa-2026/submissions/latest.json` 和对应报告为准。

## Santa 互动报告

课程正文来源是 `competitions/santa-2026/docs/learning-path.md`；各代算法进阶课独立维护于 `docs/method-lab.md`，历史成绩仍核对 `docs/algorithm-evolution.md`，页面框架和原有互动组件在 `docs/report_template.html`。构建脚本把 Markdown 渲染为 HTML、在构建期把数学公式转成离线 MathML，并内嵌图表与模拟器：

```bash
python -m pip install -r competitions/santa-2026/docs/requirements-docs.txt
python competitions/santa-2026/docs/build_report.py
python competitions/santa-2026/docs/build_report.py --check
```

构建依赖固定为 `Markdown==3.10.2` 与 `latex2mathml==3.81.1`；两者只在构建时使用，生成的报告不依赖网络、CDN 或客户端渲染器。输出路径固定为 `competitions/santa-2026/Santa-2026-Interactive-Report.html`，`--output` 可写到临时路径。

### 历史 V11 等价重构验收

本次工程重构把旧的 V9/V10/V11 运行目录合并为按职责组织的 V11，并同步模拟器、报告与统一入口。验收记录在 `competitions/santa-2026/docs/refactor-acceptance.md`；构建前先运行 Santa 测试，确认 `docs/reports/v11.json` 的 report-only 证据校验与 `submissions/latest.json` 仍指向真实 V10 CSV，再刷新源码指纹：

```bash
python -m unittest discover -s competitions/santa-2026/tests -p 'test_*.py' -v
python web/build/build.py --refresh-santa-review
python web/build/build.py
```

### 可选的 V8 重构复现报告

`competitions/santa-2026/docs/reports/v8-refactor.json` 是可选数据源，不是构建依赖：

- **文件缺失**：互动报告在「10.4 重构验收状态」显示「尚未生成」，继续使用固定的原始 `v8.json` 与 `submissions/latest.json`，构建和 `--check` 正常通过。
- **文件存在且校验通过**：展示重构复现的成绩、验证题数、逐题程序/八阶段一致性、测试结果与提交信息。
- **文件存在但无效或校验失败**：显示「校验未通过」及具体原因，不标记为等价重构成功，不更新最佳成绩或回放槽位。

当前校验把该报告固定对照原始 `v8.json`（不依赖当前 `latest.json` 指向的版本）：顶层与嵌套 commit 一致；题数/验证数/分数/最长步数/输入输出哈希与原始 V8 一致；`baseline_run` 与 `refactored_run` 的八阶段 `v7,list_schedule,v8,v81,v82,v8group_strict,v8group_neutral,v8final` 逐键一致且末阶段等于分数；逐题程序差异为 0；题数覆盖与改善/持平/退化计数自洽；checkpoint 记录数与完整性、分组测试 45+7+15=67 与 `passed`/`failed` 一致；哈希格式、整数类型（拒绝 bool）、练习题与正式题数据集隔离、`limitations` 保留。任何矛盾都显示「校验未通过」而不是成功。示例结构（历史字段）：

```json
{
  "kind": "santa-v8-refactor",
  "baseline_commit": "9337a3549bea09257cbf36ae1f8da2cbd452942b",
  "refactor_commit": "<commit or null>",
  "puzzles": 1000,
  "score": 194444,
  "validated": 1000,
  "submission_sha256": "6f15091bcfddf4335f69126c2088696dfa7a9a3fcb9c4de6dbaa448aca1279fd",
  "per_puzzle_programs_match": true,
  "stage_metrics_match": true,
  "score_matches_archived_v8": true,
  "tests": {"passed": 38, "failed": 0},
  "unverified": []
}
```

该报告只用于展示等价重构的复现证据，不新增历史成绩曲线节点，不强制新增 CSV 回放槽位，不覆盖 `v8.json`，也不修改最佳成绩指针。校验只核对报告字段与现有机器可读记录是否自洽，不重新执行求解。测试使用临时 mock 报告，不把模拟数据提交为正式实验记录。
