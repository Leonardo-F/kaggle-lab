# Santa 2026 提交 CSV

研究分支交接使用 [137,137 步从零解](joint-fresh-score-137137.csv)和 [136,460 步历史融合解](joint-hybrid-score-136460.csv)。[历史里程碑](joint-milestones/joint-hybrid-score-136743.csv)另存。见[逐题来源与双回放](../docs/joint-construction.md)。比赛用 CSV 只含题号和运算程序，不含官方题面。

**V17 新归档（2026-12-19 最新，均 1,000/1,000 通过 Python+BigInt 双回放）**：独立解 [135,330](joint-fresh-score-135330.csv)（R04）→ [134,835](joint-fresh-score-134835.csv)（R06）→ [134,336](joint-fresh-score-134336.csv)（R09）→ [134,032](joint-fresh-score-134032.csv)（R11）→ [133,863](joint-fresh-score-133863.csv)（R14）→ [133,641](joint-fresh-score-133641.csv)（R17）→ [133,573](joint-fresh-score-133573.csv)（R19）→ [133,477](joint-fresh-score-133477.csv)（R21）→ [133,447](joint-fresh-score-133447.csv)（R23）→ [133,411](joint-fresh-score-133411.csv)（R25）→ **[133,345](joint-fresh-score-133345.csv)**（R27）；历史融合解 [135,126](joint-hybrid-score-135126.csv)（R04）→ … → [133,644](joint-hybrid-score-133644.csv)（R15）→ [133,463](joint-hybrid-score-133463.csv)（R18，融合 F8）→ [133,405](joint-hybrid-score-133405.csv)（R20，融合 F9）→ [133,321](joint-hybrid-score-133321.csv)（R22，融合 F10）→ [133,295](joint-hybrid-score-133295.csv)（R24，融合 F11）→ [133,261](joint-hybrid-score-133261.csv)（R26，融合 F12）→ [133,204](joint-hybrid-score-133204.csv)（R28，融合 F13）→ [133,141](joint-hybrid-score-133141.csv)（R30，H 直接优化）→ [133,093](joint-hybrid-score-133093.csv)（R31，H 直接优化）→ [133,022](joint-hybrid-score-133022.csv)（R32，H 直接 multibias）→ [132,975](joint-hybrid-score-132975.csv)（R33，H 直接 multibias）→ [132,923](joint-hybrid-score-132923.csv)（R34，H 直接 multibias）→ [132,878](joint-hybrid-score-132878.csv)（R35，H 直接 multibias）→ [132,845](joint-hybrid-score-132845.csv)（R36，H 直接 multibias）→ [132,819](joint-hybrid-score-132819.csv)（R37，H 直接 multibias）→ [132,787](joint-hybrid-score-132787.csv)（R38，H 直接 multibias）→ [132,766](joint-hybrid-score-132766.csv)（R39，H 直接 multibias）→ [132,729](joint-hybrid-score-132729.csv)（R40，H 直接 multibias）→ [132,702](joint-hybrid-score-132702.csv)（R41，H 直接 multibias）→ [132,683](joint-hybrid-score-132683.csv)（R42，H 直接 multibias）→ [132,651](joint-hybrid-score-132651.csv)（R43，H 直接 multibias）→ [132,622](joint-hybrid-score-132622.csv)（R44，H 直接 multibias）→ [132,604](joint-hybrid-score-132604.csv)（R45，H 直接 multibias）→ [132,583](joint-hybrid-score-132583.csv)（R46，H 直接 multibias）→ [132,564](joint-hybrid-score-132564.csv)（R47，H 直接 multibias）→ [132,549](joint-hybrid-score-132549.csv)（R48，H 直接 multibias）→ [132,532](joint-hybrid-score-132532.csv)（R49，H 直接 multibias）→ [132,517](joint-hybrid-score-132517.csv)（R50，H 直接 multibias）→ [132,510](joint-hybrid-score-132510.csv)（R51，H 直接 multibias）→ **[132,493](joint-hybrid-score-132493.csv)**（R52，H 直接 slack8）。完整中间快照见 `docs/v17-r*.md`；来源、净贡献和复现命令见 [V17 R04](../docs/v17-r04.md) … [V17 R52](../docs/v17-r52.md)。`latest.json` 仍只指向正式 V10 发布，不指向这些研究归档。

## 正式版本和旧版混合归档

| 文件 | 类型 | 本地验证步数 |
| --- | --- | ---: |
| `elf-calculator-independent-v10-score-164306.csv` | **正式发布指针 V10 Full** | **164,306** |
| `elf-calculator-independent-v9-score-175604.csv` | 独立 V9（历史，从对应 Git 提交复现） | 175,604 |
| `elf-calculator-independent-v8-score-194444.csv` | 独立 V8 Final（历史） | 194,444 |
| `elf-calculator-independent-v7-score-198388.csv` | 独立 V7（历史） | 198,388 |
| `elf-calculator-merged-v8-v9-score-174884.csv` | V8+V9 混合归档（非算法版本） | 174,884 |

命名规则：`elf-calculator-independent-<版本>-score-<本地验证步数>.csv`；混合归档为 `elf-calculator-merged-v8-v9-score-<步数>.csv`。分数写在文件名里，不同结果不会重名，也不会覆盖旧文件；旧版本按同一规则并存，方便逐题对照。

`latest.json` 是**当前可下载、已验证的独立发布指针**，现在指向 **V10 Full**（164,306 步、1,000/1,000 题通过独立验证、最长 349、输出 SHA-256 `171e6e00…`）。它不指向混合归档：174,884 是两份独立结果逐题取短后的后处理结果，不是独立算法版本，也不进入正式版本曲线。

V11 的冻结研究成绩是 **158,955**（1,000/1,000 本地验证、最长 348），但原研究交付没有正式提交 CSV；`docs/reports/v11.json` 以 `artifact_status: "report-only"` 记录它，构建器会拒绝把它当作可下载最佳。V8–V11 归档择优 **158,585** 同样只有验证记录（`docs/v11/merged_validation.json`），不进入本目录。当前默认 V12 的本地运行与跨版本逐题择优另见 [V12 验收](../docs/v12-preview-acceptance.md)。

V10 CSV 由用户交付的 Linux/GCC 研究运行生成；本仓库用 `src/verify.py` 对官方 1,000 题做了全量回放，确认 1,000/1,000 合法、164,306 步。本次合入没有重新跑完整 1,000 题，因此 `latest.json` 指向的是**已验证的研究结果**，不是本机全量重解结果；本机独立重解的证据见 [v10.json](../docs/reports/v10.json) 与 [逐题指标](../docs/reports/v10-full1000-metrics.csv)。

混合归档必须由独立后处理工具从两份独立 CSV 重新生成并独立验证，不能作为求解输入：

```bash
python src/merge_submissions.py data/puzzles.csv \
  submissions/elf-calculator-independent-v8-score-194444.csv \
  submissions/elf-calculator-independent-v9-score-175604.csv \
  -o /tmp/v8-v9-merged.csv --expect-score 174884
python src/verify.py data/puzzles.csv /tmp/v8-v9-merged.csv
```

`../docs/reports/` 保存每次全量复跑的认证报告（题数、最长程序、来源哈希、阶段分数和命令）；V10 的报告是 `../docs/reports/v10.json`，V9 的报告是 `../docs/reports/v9.json`，混合归档是 `../docs/reports/v8-v9-merged.json`，原始研究交接证据在 `../docs/reports/v9-stage2-ablation.json`。

## 历史版本

263,575 到 270,771 的 9 份 `elf-calculator-score-*.csv` 已移出工作区，原文保存在提交 `64db409` 中，需要时按原名取回：

```bash
git show 64db409:competitions/santa-2026/submissions/elf-calculator-score-263575.csv > /tmp/263575.csv
```
