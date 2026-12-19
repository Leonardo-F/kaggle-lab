# Q1 化学候选对照：输入门禁与 Q2 工程补缺（2026-12-20）

**结论：Q1 在输入门禁处停止。** 官方验证器包 34/34 文件哈希核对通过；但本机没有 V3.7 基线检查点 `base_offset_candidate.npz`、28 个 V3.7 输出和 3 张回执，也没有可作对照的自研候选（V4.4 的 `chem219_12_canonical.npz` 与最终提交包）。按 [路线图](next-research-roadmap.md)，缺输入时不拿公开成品代填、不重跑旧拟合，先做 Q2 工程补缺。补缺后同一门禁重试仍被阻塞，因此按停止规则结束：没有运行化学候选对照，没有产生或改动任何分数，没有改 V2.10 Pilot 或 `main`，没有提交 Kaggle，也没有推送。

- 路线图：[next-research-roadmap.md](next-research-roadmap.md)，本轮开始时 sha256 `e23a32fe…`（文末已追加本轮执行记录；当前哈希见 SHA256SUMS），基线 `main@6f9c2ab…`；本轮分支 `research/google-quantum-roadmap`，起点 `ba7d849`。开始前工作树干净，`git fetch origin --prune` 后与 `origin/research/google-quantum-roadmap` 相差 0/0。
- 输入清单：[q1-input-manifest.json](q1-input-manifest.json)（117 条：official 34、v37 32、v44 32、pilot 19；其中 98 条为 Q1 必需）。
- 机器审计：[input-audit.json](../experiments/q1-evidence/input-audit.json)（脚本 [q1_input_audit.py](../experiments/q1_input_audit.py)）。
- 官方样例回归：[sample-verification.json](../experiments/q1-evidence/sample-verification.json) · [默认预算 meta](../experiments/q1-evidence/sample-verification-meta.json) · [4-shot JSON](../experiments/q1-evidence/sample-verification-4shots.json) · [4-shot meta](../experiments/q1-evidence/sample-verification-4shots-meta.json)
- 独立等价性/测试：[benchmark-regression.json](../experiments/q1-evidence/benchmark-regression.json) · [日志](../experiments/q1-evidence/benchmark-regression.log) · [单元测试日志](../experiments/q1-evidence/unit-tests.log)
- 文件哈希：[SHA256SUMS](../experiments/q1-evidence/SHA256SUMS)

## 1. 输入门禁：官方包完整，自有候选缺失

### 1.1 官方数据（34/34 通过）

官方数据在 main workspace 的 `competitions/google-quantum-circuit-compilation/google-verifiable-quantum-circuit-compilation/`，不在 worktree 内；本轮只用 `--data-root` 只读使用，运行产生的 `__pycache__` 已删除，目录仍是 34 个非隐藏文件（`.DS_Store` 与 `__pycache__` 不计入 34 个成员）。

| 对象 | 期望 SHA-256 | 依据 | 实测 |
| --- | --- | --- | --- |
| `verifiers/dfthcsos/verify.py` | `0775be7a528922367caebe9e4d051d6199811f1aefeaa4b793eaaa4621b8ec9d` | v3-validation `verifier_sha256.dfthcsos` | 一致 |
| `verifiers/invsqrt/verify_submission_invsqrt.py` | `ddef520dec6b68d1cf0a6f328ddd36d79eb84570b9192cf3f7acaf073f06733a` | v3-validation `verifier_sha256.invsqrt` | 一致 |
| `verifiers/dqi/verify_submission_dqi.py` | `f14274bc0943fb9769ddb01131be6063191a15009fe1caf1d4bdd9fd25194e65` | v3-validation `verifier_sha256.dqi` | 一致 |
| `verifiers/dfthcsos/FeMoCo76o113e.fcidump` | `e5a48af746fd075026dec9e8f5df2d363802a121e8c53af9a0b984bde695e1bd` | SCORING_README | 一致 |
| `verifiers/dfthcsos/FeMoCo76o113e.fixed_shifts.npz` | `7b7facf63fe35a9d9d3d00787ffdb700c863fa845fe4724d7f7c54778151cd87` | SCORING_README | 一致 |
| `verifiers/dfthcsos/SCORING_README.md` | `c2228569f96e58e118419bc32be2be9e33d6abffb8117cb0b91e1fc25b2a0230` | 本轮记录 | 一致 |

- 34 个官方文件逐一列入清单并全部匹配；`observed_members = expected_members = 34`，无缺失或额外文件。审计也把 4 个来源文档哈希与官方树一致性纳入 `q1_gate.checks`（均为 True）。
- 4 个来源文档哈希也一致：`docs/v3-validation.json`（`3548…`）、`docs/pilot.json`（`7a04…`）、历史提交 `e68c006` 的 V4 `results.json`（`7248…`）、`SCORING_README.md`（`c222…`）。
- `v3-validation.json` 的 `bundle_sha256`（`6bc3…`）是原 ZIP 的哈希；本机只有解压目录，不能重算 ZIP。改用全部 34 个成员哈希 + 文档记录哈希核对，成员数与 `verified_input_members.official = 34` 相符。
- 官方包内的 `kickmix/kickmix.so`（`c66b…`）是 **ELF 64-bit x86-64**，本机 macOS arm64 无法载入；本轮用隔离环境 `/tmp/qcc-q1-venv` 中的 PyPI `kickmix==1.0.0`（cp313 macOS arm64 wheel）、`numpy==2.3.5`、`scipy==1.17.0`，Python 3.13.2。版本与历史运行一致，但 OS/Python 与历史 Linux x86-64 / Python 3.12.16 不同，不能称为 Kaggle 环境复现。

### 1.2 自有候选与冻结输入（全部缺失）

| 组 | 期望 | 数量 | 实测 |
| --- | --- | ---: | --- |
| `official` | 官方 34 文件 | 34 | **34/34 一致** |
| `v37` | 1 个检查点 + 28 个输出 + 3 张回执 | 32 | **0/32 找到** |
| `v44` | 4 个检查点/包 + 28 个包成员 | 32 | **0/32 找到** |
| `pilot` | 18 个成员 + 1 个 V2.8 检查点 | 19 | 0/19 找到（非 Q1 必需） |

`q1_gate.ready = false`；98 条 Q1 必需期望中只有官方 34 条通过，64 条缺失（全部来自 `v37` 与 `v44`）。

关键缺失（完整哈希表见 [q1-input-manifest.json](q1-input-manifest.json)）：

| 用途 | 期望文件 | 期望 SHA-256 |
| --- | --- | --- |
| V3.7 基线检查点 | `base_offset_candidate.npz` | `219fbe6b8f85a7bfe75be9ede4ec9a196af91146df091c095d408a5caebec3c4` |
| V3.7 化学验证回执 | `results/v37-chemistry-official.json` | `e197671344b694a7d858fd3bc466e589f0960647bafe7ad2aae1a4d122036d60` |
| V3.7 冻结 Invsqrt 回执 | `results/v37-invsqrt-official.json` | `79e82591ebe60731341a99f82949cd6312d0046e9e3bcc140baec3cd67cfbe32` |
| V3.7 冻结 DQI 回执 | `results/v37-dqi-segmented.json` | `968c894a61529d9ca6bcc14a007758b76f63483c763f790705cd4eb3af64f8c0` |
| V3.7 化学输出 | `dfthcsos/angle_k_0..24.kmb` + `dfthcsos/submission.npz` | 26 个哈希见 manifest |
| V3.7 冻结非化学电路 | `invsqrt.kmb`、`dqi.kmb` | `c30b5969…`、`49e65ae7…` |
| V4.4 候选起点 | `recovery/v44/chem219_12_canonical.npz` | `673963c92da2843a06b555b6bec212455a0d2d49eb7f4e8518fa2cc8aa07c60a` |
| V4.4 中间/入口检查点 | `gauged.npz`、`offset.npz` | `a1de2781…`、`5f024112…` |
| V4.4 最终包 | `submission.zip`（60,023,458 B，28 成员：25 angle kmb + `submission.npz` + `dqi.kmb` + `invsqrt.kmx`） | `3b1fe099f91d147ea562d9537528127573694b4c7ccec149f5897b8bd8e117fa` |

查找范围：审计脚本在 worktree 赛题目录和 main workspace 赛题目录按期望 basename 扫描（跳过官方数据目录，共 121 个文件、无候选命中，见 `search` 字段）；独立审计对这两个目录的 150 个文件（含官方 34 文件）做全量 SHA-256 扫描；另用 `find`（`~/Desktop`、`~/Documents`、`~/Downloads`、`/tmp`，深度 4–5）与 `mdfind` 搜 `base_offset_candidate.npz`、`chem219_12_canonical.npz`、`mix_0_0_0_3.kmx`、`*.npz`，均无命中（命令与输出见 [manual-search.json](../experiments/q1-evidence/manual-search.json)）。Git 的 `--all` 历史没有候选检查点 blob；V4 报告与 `results.json` 仅在历史提交 `e68c006`，当前树不存在；忽略项中也未发现候选检查点。

因此，**没有可核验的 V3.7 基线，也没有可核验的自研候选**；没有拿官方 public sample 或公开成品替代缺失的自有文件。

## 2. Q2 工程补缺

### 2.1 环境、磁盘与验证器预算

| 项目 | 记录 |
| --- | ---: |
| 主机 | macOS 27.2.1 arm64（Darwin 27.2.0），10 CPU，16 GiB RAM |
| 可用磁盘 | 约 49.8 GiB（`input-audit.json` 的 `environment.disk.free_bytes` = 53,500,432,384 B；样例运行记录 `df -h` 为 51Gi，统计口径/时点不同） |
| 官方数据 | 994 MB（34 文件）；样例 `sample_submission/dfthcsos` 22 MB |
| Python 环境 | `/tmp/qcc-q1-venv`，Python 3.13.2，numpy 2.3.5，scipy 1.17.0，kickmix 1.0.0（PyPI macOS arm64 wheel） |
| 官方 `kickmix.so` | `c66b…`，ELF 64-bit x86-64，本机不可载入 |
| 样例默认预算 | 3,976 地址 × 64 = **254,464 shots**；实测 41.01 s，峰值 RSS **1,129.98 MiB**（peak footprint 1,125.77 MiB） |
| 样例小规模 | 3,976 地址 × 4 = **15,904 shots**；实测 25.93 s，峰值 RSS 1,030.91 MiB |
| V3.7 化学默认预算 | 3,976 地址 × 64 = 254,464 shots；**未运行**（缺输入） |
| V4.4 化学默认预算 | 2,047 地址 × 64 = 131,008 shots（V4 账本记录 `verified_shots=131008`）；**未运行**（缺输入） |

说明：

- 样例默认预算是真实跑完的（exit 0，PASS）；4-shot 的 25.93 s 说明耗时中有一部分是固定载入开销，不能按 shot 数简单线性外推。V3.7 与样例同为 3,976 地址，V4.4 为 2,047 地址；本机同类化学题的默认预算量级约为“一次 64-shot 数十秒、峰值内存约 1.1 GiB”。这些只是容量规划参考，不是对缺失候选的成本或通过率的预测。
- 磁盘上官方数据占 994 MB；本机约 50 GiB 可用空间足够保存若干份化学候选（V4.4 最终包 60 MB 级别），但本轮没有生成或保存任何检查点。
- 样例默认预算运行只写约 1.5 KB JSON；`df -k` 的窗口变化有同机并发活动，不作归因（详见 meta）。

### 2.2 官方样例提交的可载入性与等价性回归

用原版 `verifiers/dfthcsos/verify.py` 从 `verifiers/` 目录对官方 `sample_submission/dfthcsos` 运行（`--salt ''`，默认 64 shots/address；公开空盐只用于可复现回归）：

| 指标 | 实测 | SCORING_README 预期 | 判定 |
| --- | ---: | ---: | --- |
| status | PASS | PASS | 一致 |
| score | 3,355,599,588.3155375 | 3,355,599,588.3155365 | 差 9.54e-7（2 ULP，相对 2.84e-16） |
| lambda_eff | 49.301369250574396 | 49.30136925057438 | 差 1.42e-14（2 ULP） |
| T_total | 93,237 | 93,237 | 相等 |
| Q_total | 730 | 730 | 相等 |
| verified_shots | 254,464 | 254,464 | 相等（3,976×64） |
| error_1 / error_2 | 0.003185195 / 0.018639571 | 均 <0.020 | 通过 |
| Lambda / E_gap | 308.4559397330945 / 3.965477244291833 | >49.0 / >3.914898 | 通过 |

- 资源分解也与 README 一致：ANGLE 119 qubits、79,480 Toffolis（39,740/趟），heuristic 13,757 = 846+9,461+3,450；persistent 186、temporary 544；`angles_within_cap=true`。
- 4-shot 小规模回归也是 PASS；与默认预算 JSON 深比较**仅 `verified_shots` 不同**（254,464 → 15,904），`score`、`lambda_eff`、T/Q、metrics、resources、`submission_sha256` 全部相同。它只证明载入/计分等价；统计强度仍以默认 64-shot 证据为准，**4-shot 不作为成本结论**。
- 独立 `evaluate_words`（直接用样例 `angle_words`）复算的 metrics 与上面一致：`Lambda=308.4559397330945`、`E_gap=3.965477244291833`、`lambda_eff=49.301369250574396`；`resource_costs`/`score_from_metrics` 复算 T_total=93,237、Q_total=730、score=3,355,599,588.3155375。`submission_sha256=276d464f…`。
- 等价性重建：用官方 `example_submission/angle_k_reference_circuit.py`（`--brot 12 --batch-size 8 --format kmb`）从 `angle_words` 重建 10 条电路（1.45 s）。10/10 `.kmb` 与原样例逐字节一致；重建前后 `evaluate_circuits`（64 shots）的 words/resources/score/submission_sha256 全部相同，并与默认预算回执逐字段一致。原样例 13 个文件哈希未变。

### 2.3 冻结项、单元测试与本地缺失复核

- 冻结两题一致：`docs/pilot.json` 与 `docs/v3-validation.json` 的 `invsqrt.kmb`、`dqi.kmb` 哈希相同（`c30b…`、`49e6…`）；V3.7 记录的非化学成本等于 Pilot 的对应成本。公开样例的 `invsqrt.kmb`/`dqi.kmb` 哈希与冻结值不同（`e2bf…`/`9594…`），不能当作冻结文件。用 `algorithms.cost_model.overall_score` 与记录成本复算 V3.7 组合分 = **6.432109817661555**，与 `v3-validation.local_aggregate` 完全相等。注意这是**记录值复算**，不是重新验证后的分数；3 张 V3.7 回执本地缺失，无法运行 `qcc.py score`。
- 官方样例 `submission.npz` 有 7 个键（含辅助 `angle_words`）；官方 `load_inputs/load_tree_edges` 可读，仓库 `algorithms.submission.read_arrays` 严格要求 6 键并会拒绝（实测 `qcc.py verify --task dfthcsos ...` 返回 `blocked-or-failed` 与该 `ValueError`，见 [wrapper-sample-rejection.json](../experiments/q1-evidence/wrapper-sample-rejection.json)）。该差异是已知设计差异，本轮不改；官方样例回归走原版入口。
- 单元测试（`/tmp/qcc-q1-venv/bin/python -m unittest discover -s experiments -p 'test_*.py' -v`）：主运行 56 项中 55 通过、1 失败，失败是 `test_benchmarking.PublicBenchmarkTests.test_verification_routes_the_original_directory_cli` 的 macOS `TMPDIR` 符号链接路径字符串（`/var/...` vs `/private/var/...`），与电路、哈希、评分无关。把 `TMPDIR` 解析为 `/private/var/...` 诊断重跑 56/56 OK（8.853 s）；lead 也按同一方式复跑确认 56/56。未改测试。完整日志见 [unit-tests.log](../experiments/q1-evidence/unit-tests.log)。
- 独立审计另对两个赛题目录的 150 个文件做全量 SHA-256 扫描：V3.7 的 28 个 output + `base_offset_candidate.npz` + `chem219_12_canonical.npz` 共 30 个预期文件全部缺失（0/30 命中）。

## 3. 停止点、复现与解锁条件

按路线图停止规则：核心输入缺失，已在 Q2 工程补缺后重试同一 Q1 门禁，仍缺失。本轮到此停止。未运行的检查：

- 未运行 V3.7 / V4.4 化学候选的小规模或默认预算验证；
- 未比较两套候选的 matrix element 误差、线路载入行为或资源成本；
- 未在重新验证后重算组合分（仅按记录成本复算一致性，见 §2.3）；没有修改 V2.10 Pilot、`main` 或任何提交/回执。

**解锁条件**（把文件放回本地后先跑审计；全部匹配才 `ready=true`）：

1. V3.7：`base_offset_candidate.npz`（`219fbe…`）+ 3 张回执 + 28 个输出哈希；
2. 一个自研候选：V4.4 的 `chem219_12_canonical.npz`（`6739…`）及配套的 `gauged.npz`、`offset.npz`、最终包（或另一套可验哈希的自有候选）；
3. 官方数据已在本机（本轮 34/34 通过）。

复现命令（在赛题目录；`--data-root` 指向解压的官方数据）：

```bash
# 1) 输入门禁（只读；缺失时 `--require-ready` 返回 exit 1）
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python experiments/q1_input_audit.py \
  --data-root /path/to/google-verifiable-quantum-circuit-compilation \
  --search-root . --search-root /path/to/main/competitions/google-quantum-circuit-compilation \
  --output experiments/q1-evidence/input-audit.json

# 2) 官方样例默认预算验证（本机 41.01 s；4-shot 用 --shots-per-address 4）
cd /path/to/google-verifiable-quantum-circuit-compilation/verifiers
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python dfthcsos/verify.py \
  ../sample_submission/dfthcsos --salt ''

# 3) 单元测试（macOS 上 TMPDIR 需解析到 /private/var/... 才能 56/56）
cd <worktree>/competitions/google-quantum-circuit-compilation
TMPDIR=$(python3 -c 'import os; print(os.path.realpath(os.environ["TMPDIR"]))') \
  PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python -m unittest discover -s experiments -p 'test_*.py' -v
```

环境重建：`python3.13 -m venv /tmp/qcc-q1-venv && /tmp/qcc-q1-venv/bin/python -m pip install -r requirements.txt`（numpy 2.3.5 / scipy 1.17.0 / kickmix 1.0.0）。

## 4. 本轮文件

- [q1-input-manifest.json](q1-input-manifest.json)：最小输入清单与来源哈希（117 条）。
- [q1-input-audit.md](q1-input-audit.md)：本文。
- [q1_input_audit.py](../experiments/q1_input_audit.py)：只读输入门禁审计。
- [q1-evidence](../experiments/q1-evidence/)：官方样例默认/4-shot 回执与 meta、独立等价性回归、单元测试日志、输入审计 JSON、手工搜索与包装器拒绝记录、`SHA256SUMS`。
- 根 `.gitignore`：把 `google-quantum-circuit-compilation/` 收窄为 `competitions/google-quantum-circuit-compilation/google-verifiable-quantum-circuit-compilation/`。原规则会连同赛题目录下的新增文件和证据一起忽略；收窄后官方数据目录仍被忽略，新增研究记录可正常跟踪。

复审修正（提交前）：`q1-input-manifest.json` 中 V4.4 `submission.zip` 的 role 文案曾误写为 29 成员，按 V4 账本的 `package.members` 更正为 28；manifest 哈希因此由 `5cd6…` 变为 `7446…`。`input-audit.json` 已用修订后的 manifest 重跑；`benchmark-regression.json` 的 `sources_sha256` 同步了新哈希，并在 `post_review_manifest_fix` 记录旧/新哈希。其余实测结果未变。
