# Kaggle Lab 项目协作规则

本文件记录仓库内的工作约定。用户在当前任务中的明确要求优先；赛题规则、数据许可与仓库中的来源说明同样需要遵守。开始工作前先检查当前分支、工作区状态、相关赛题 README 和该赛题 `docs/` 进展，避免覆盖其他正在进行的修改。

## 远程推送

- **未经用户在对话中的明确同意，不得执行 `git push`，也不得创建、修改或删除远程分支、标签、Release 或其他远程写入操作。**
- 默认只做本地修改和本地提交。完成改动后报告提交 SHA、待推送内容和验证结果，等待用户明确同意后再推送。
- 用户对某一次推送的同意只覆盖那一次；之后的新提交需要重新确认。
- 如果未获同意或权限不足，保留可检查的本地提交，并在交付说明中写明“未推送”；不得用 force push、改写历史或其他方式绕过。

## 自主求解与来源

- 竞赛提交结果必须由本仓库的自主算法生成或改进，能够说明生成方法、输入和复现命令。不得直接把他人的最优布局、提交文件或答案替换成我们的结果。
- 可以阅读公开方案并吸收可解释的思路，也可以用公开结果比较差距；在文档中标明来源、用途，区分参考数据与自主产生的结果。
- 改善分数时同时记录算法或参数的变化、生成命令、适用范围和验证结果。不要只更新一个数字或提交文件而无法说明产生过程。

## 仓库结构与进展

- 各赛题代码、实验、模拟器和提交产物放在 `competitions/<赛题>/` 的对应位置；各赛题详细进展放在该赛题自己的 `competitions/<赛题>/docs/`，`PROGRESS.md` 保持简洁并链接到相应文档。
- 目录和 README 应保持清晰、简洁；调整位置时同步更新链接和使用命令。不要删除或覆盖仍有参考价值的历史版本。
- 提交数据前检查赛题规则、数据授权、隐私与文件大小；记录必要的数据来源，不要上传凭据或未获授权的数据。

## 正方形装箱

- CSV 结果须由自主算法生成，保存生成方法及独立验证结果。以明确的得分区分新旧版本，例如 `rectangular_core-score-<分数>.csv`，不要直接覆盖旧版。
- 清楚区分模拟器估算、本地官方评分器认证和 Kaggle 榜单分数。记录评分器版本、结果是否完整、数值格式及验证范围；未通过认证的结果不得称为已认证。
- 更新当前最佳结果时，同步检查 `competitions/squares-in-squares/submissions/latest.json`、认证报告、赛题文档及相关模拟器。只有认证和文件一致后才更新最佳版本指针。

## 模拟器与求解器同步

- `web/simulators.html` 是统一离线入口，从各赛题原始 HTML 生成。修改原始模拟器或相关数据后，按 `web/build/README.md` 重建并检查统一文件，不要只手工修改生成产物。
- 装箱模拟器先执行 `python competitions/squares-in-squares/simulator/build_standalone.py`，再执行 `python web/build/build.py`；修改 Santa 原始 HTML 后也要重新生成统一文件。
- Santa 网页使用内置 JavaScript 求解自定义题，并支持导入求解器独立生成的 CSV；回放槽位覆盖 V1–V14、V15 研究记录及历史融合，V12 为默认槽位。V11、V12、V13、V14 没有随仓库分发的 CSV，页面不得伪造回放结果。修改 `competitions/santa-2026/src/` 下的求解入口、验证器、算法模块或原生 C++ 构造源码后，核对网页回放和版本列表，再更新 `web/build/santa-review.json`。
- `web/build/santa-review.json` 分开记录当前求解器（`solver.current_version`、全部生产源码 SHA-256，包含 `algorithms/**` 的 `.py`、`.cpp`、头文件与 `native/build.py`）与历史 CSV 回放槽位（`independent_replay.versions`）。版本号只允许从 `algorithms/solver.py` 的 `SOLVER_VERSION` 静态读取；回放槽位不得由文件名推断；只有相关测试通过并人工核对回放后，才可执行 `python web/build/build.py --refresh-santa-review`，普通构建不得隐式刷新，也不要求先编译原生内核。
- Santa 互动报告以 `competitions/santa-2026/docs/learning-path.md` 为正文来源；`docs/algorithm-evolution.md` 保留完整技术演进，构建仍用它核对历史成绩，由 `docs/build_report.py` 生成，不要手改生成产物；修改正文、图表或模拟器后重建并运行 `--check`。页面自定义结果槽位只在当前会话有效，不持久化、不上传。
- 尽可能保持单文件离线可用、原有交互和导出功能。若增加浏览器 Python 运行环境，必须说明依赖、体积、离线支持和与命令行解法的差异，并实际验证；不得声称浏览器原生直接运行 Python。

## Santa 2026 求解器

- main 只保留一套按职责组织、按候选组运行的 Santa 求解器：Python 模块与 C++17 内核，唯一 CLI 为 `src/graph_solver.py`。`SOLVER_VERSION = "v12"`；`r8`（多图组合）与 `basis`（自由基底）是候选组标识，不是旧版求解器。V9/V10 与旧的 V11 转接层、`v11_frozen_fulltest/` 不再出现在运行路径，只能从 Git 提交 `01567f3912f56df937e46ff99dde56a2036cdc55` 或相应历史发布复现；V1–V8 使用固定历史提交。不要恢复 `v9.py`/`v10.py`/`v11.py` 式堆叠，也不要新增 `v12.py` 作为运行目录。
- V12 默认运行 `r8`、`basis`、`adaptive` 三组。`--version v11` 显式运行前两组。`--version v13` 运行 R08 实验组，集合搜索使用 `set_walk`。`--version v14 --families ...` 从同题自产的 R08 程序运行 R09 后处理。原生构建另编译 `bloom`、`rational` 和 `snapshot_synthesis`，复用现有 `factor` 和 `hyper`，不带研究二进制。schema 7 将版本、候选组和宏纳入指纹；V11、V12、V13、V14 和冻结研究各用独立检查点。`--mode optimize` 与 `--mode hybrid` 仅接收显式声明且回放合法的输入，检查点另绑定输入字节、策略与预算。
- 算法变更必须从官方题目独立求解，并用 `src/verify.py` 与测试验证；等价重构必须逐题比较程序、候选指标与组内结果，不能只比较总分。冻结的候选顺序、随机种子、等长规则、MILP 墙钟预算、原生超时与调度参数不得在没有全量证据时改动。
- 原生构造必须先执行 `python competitions/santa-2026/src/algorithms/native/build.py`，二进制输出到被忽略的 `experiments/native-current/`；不提交编译产物，也不使用研究归档中的预编译二进制作为发布依赖。八个内核为 `order`、`factor`、`bilayer`、`congruence`、`hyper`、`synth`、`basis`、`synth_extended`，源码须与冻结研究逐字节一致。构建记录编译器、flags、源码与二进制 SHA-256。`SANTA_CXX` 等显式工具链选择优先于缓存，切换编译器必须触发重新构建；不能用旧 manifest 的二进制冒充当前显式工具链。
- 检查点（schema 7）绑定输入 SHA-256、固定分层、V11 两组、V12 三组或 V13、V14 各一组任务，V14 另绑定所选题的家族标签、全部生产 Python（含 `algorithms/**`）、全部生产 C++ 源、兼容头与 `native/build.py`、实际二进制哈希、编译器/平台、Python/NumPy/SciPy 与线程环境；旧源码生成的数据库只能回到产生它的提交续跑，不得放宽指纹校验。`--stop-after` 限制新组任务数（V11 每题两组，V12 三组，V13、V14 各一组），有该参数时不导出；只有全题完成并独立验证通过才原子导出。
- `submissions/latest.json` 只指向有真实 CSV、全量独立验证与哈希的最佳归档（当前 V17 逐题最优，132,487，唯一维护 CSV `submissions/joint-best-per-puzzle-score-132487.csv`）；2026-12-20 按用户要求清理的旧 CSV 留在提交 `12c4f21` 的 Git 历史中，见 `docs/submissions-best-2026-12-20.md`。V11 的 158,955 记录在 `docs/reports/v11.json`（`artifact_status: "report-only"`）与 `docs/v11/` 证据中，**没有**正式 CSV，不得把 latest.json 改指 V11，也不得创建虚假 CSV。V8–V11 归档择优 158,585 由后处理得到，不是独立算法版本，不进入正式版本曲线。
- 历史报告、提交 CSV、互动报告与离线回放是研究证据，不得随源码重组删除。官方题目数据、SQLite 检查点和临时结果不提交到 Git。
- 修改 `src/` 求解入口、验证器或算法模块后，同步检查模拟器回放、`web/build/santa-review.json` 与统一入口的构建状态。

## 沟通与提交信息

- 与用户沟通时默认使用中文，包括进度说明、方案取舍、测试结果、失败项、风险、未完成事项和交付总结；代码、命令、文件路径及必要的专有名词可保留原文。
- Git 提交信息使用中文描述改动内容和原因，标题建议沿用 `type(scope): 中文摘要`，正文用中文说明改了什么、为什么改、验证了什么；不要只写英文。
- 本规则生效前已有的英文提交不追溯改写，以免重写历史；新提交按中文规范执行。

## 验证和交付

- 根据改动运行相关测试；结果涉及得分、合法性或导出时，额外验证对应结果和边界情况。涉及模拟器时执行 `python -m unittest discover -s web/tests -p 'test_*.py' -v`，并在条件允许时检查本地离线打开、切换、计算与导出。
- 报告实际运行过的验证、使用的数据及其范围；明确说明未运行的检查、失败项和限制。没有证据时不要宣称功能、结果或官方提交已验证。
- 远程同步遵循上面的“远程推送”规则：未获用户明确同意不推送。获得同意后，推送前检查远程分支是否发生变化，避免覆盖他人的提交；遇到权限或审批限制时，保留可检查的本地提交并如实说明。
