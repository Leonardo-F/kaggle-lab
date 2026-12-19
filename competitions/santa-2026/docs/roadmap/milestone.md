# M0　复现 Work 千步里程碑

> 历史复现：此页命令依赖清理前的旧 CSV；使用 `git worktree add --detach /tmp/santa-history 12c4f21` 后在该 worktree 的赛题目录恢复原环境。V17 R01 未找到 Work 原件，当前实验请读 [V18](v18-plan.md)。

[返回路线图](README.md) · [归档起点与双回放](../joint-construction.md) · [台账](experiment-template.md)

先追 **134,728**。它是现有文件中最后一次比上次里程碑至少少 1,000 步的融合解。随后保存的 **134,631 / 135,435** 是核验细节更全的一对快照。以下 Work 文件均在 Git 归档之外，归档 PR 只以 `a578a3d` 为准。本页给出找回原实验及缺少原环境时的复现办法。

## 先分清三个验收层级

1. **文件回放。** 从原保存位置读 CSV，核对摘要、步数和 Python / BigInt 两套执行结果。下表已逐份复核，每份都通过 1,000/1,000 题。旧 Git 文件最长 297 步，四份 Work 文件最长 296 步。
2. **逐题复算。** 对比不同快照，重算实际净贡献。配对快照有逐题台账。里程碑只能对确有证据的程序追踪来源。
3. **重新生成。** 从冻结父程序、代码和参数重新搜索。不得将要复现的 CSV 或之后的快照喂给搜索。仅总分相同叫同分，全部题号及程序哈希相同叫逐题一致，文件 SHA-256 也相同才是字节一致。本次未重跑生成过程。

| 路线与文件 | 步数 | 比较起点 | 更短 / 持平 / 变长 | 净省 |
| --- | ---: | ---: | ---: | ---: |
| H0　`joint-hybrid-score-136460.csv` | 136,460 | Git 基点 | — | — |
| M1　`joint-hybrid-score-135733.csv` | 135,733 | H0 | 371 / 629 / 0 | 727 |
| M2　`joint-hybrid-score-134728.csv` | **134,728** | M1 | 529 / 471 / 0 | 1,005 |
| H1　`joint-hybrid-score-134631.csv` | 134,631 | M2 | 78 / 922 / 0 | 97 |
| F0　`joint-fresh-score-137137.csv` | 137,137 | Git 独立基点 | — | — |
| F1　`joint-fresh-score-135435.csv` | 135,435 | F0 | 659 / 341 / 0 | 1,702 |

千步通知从前一个快照 136,743 算起，M1 省 1,010，M2 再省 1,005。研究净贡献从 H0 算，M2 省 1,732，改善 667 题，另 333 题程序原样保留。按路线图三个题面组，242 / 211 / 547 题分别省 603 / 469 / 660 步。M2 到 H1 另有 30 题等长换程序，不能给它们记节省。

## 复原技术路线

### 有原工作区时，优先找回运行配方

先只读检查 `git status --short`、`git cat-file -t 1d76c28`、`git show --stat 1d76c28` 和本地 `experiments/`。原 Work 提到的本地提交 `1d76c28` 在本次 GitHub 核对中未找到，另有未提交的 `twin.cpp` 线索。保留原件，勿清理旧工作区。不要假定该提交已包含每个阶段。

1. 按文件哈希查找父 CSV 和同名 JSON，查看 `fingerprint.inputs`、`binary`、`seed`、`params`、`count`、`selected`，与 `.work`、阶段清单、源码、编译清单、日志一起核对。按父哈希排序。若里程碑在作业中途截取，须恢复当时已完成题号、每个父阶段的记录范围与等长优先顺序。最终整批结果可能不同。
2. 从 F0 与 H0 分开恢复。原 Work 有多根重接、等长换边、联合删点的比较。基本做法是移除若干相连生成式，保留可达部分，为缺失的多个值共同找更短的生成路径，随后重新排程、回放。内部可经过等长状态，导出时只接受严格缩短。可参考仓库 [reconnect](../../research/joint-search/reconnect.hpp)、[walk](../../research/joint-search/walk.hpp)、[exclusion](../../research/joint-search/exclusion.hpp)。
3. 先独立优化，再逐题比较整份程序。原进度记录提到按 547 题和另 453 题分批、复用同题运算表。复现时分别记录两组的父解、节省和 CPU 秒。若找不到实现，可独立验证“多次重接复用相同的合法算式表”这一想法。每次改变可用值或依赖后仍需重检可达性、无环、整除、数值上限和寄存器调度。此替代试验单列，不宣称恢复了原算法。
4. 对 H 先保留最短合法输入，加入 F 的新完整程序，再选择混合优化候选。程序来源继承真正胜者，保留每次严格缩短的阶段。原进度还有新删点法 67 题零收益、多出口改写 64 题仅省 5 步的记录，缺原始日志时只作试验顺序参考。优先复查贡献较大的阶段，暂缓按这些低收益配置扩量。

原 Work 的小批记录中，多根重接在融合线和独立线分别省 92 和 123 步，等长换边与联合删点各有 18 和 16 步的记录。另一轮复用运算表在 64 题省 16 步，独立线的 453 题批次省 280 步。批次和父程序可能重叠，这些数字仅作找回日志的线索，不能相加或当作 M2 的归因。

**找日志时可用的名称。** F1 的每条变更链均以相应 F0 的完整链开头。按最终保留路径的相邻长度差统计，`openF` 729、`waveF` 388、`secondF` 343、`sampF` 123、`largeF` 94、`lateF` 21、`crossF` 3、`selectF` 1，共 1,702 步。常见路径包括 `openF → waveF → secondF` 和 `openF → waveF → largeF`。H1 有 `openH → bigH → blendLarge`、`openH → thinH` 等路径。各题路径不一定相同。标签本身无法确定算法、全局执行顺序、种子或预算。

**M2 的证据边界。** 逐题用规范化程序 SHA-256 依次匹配 H0、H1、F1、M1，首次匹配即停。下表仅追踪相同程序，后来的文件只用于事后核查。不能用此顺序推断 M2 生成时的决策。

| 匹配类别 | 题数 | 这些题相对 H0 净省 |
| --- | ---: | ---: |
| 与 H0 相同 | 333 | 0 |
| 与 H1 相同 | 576 | 1,496 |
| 再与 F1 相同 | 12 | 30 |
| 再与 M1 相同 | 13 | 28 |
| 上述四份均未匹配 | 66 | 178 |

588 道改善题可在配对台账中找到完全相同的程序。按上述优先顺序取匹配行的最后缩短标签，最常见的是 `secondF` 108 题、`waveF` 82 题、`openF` 62 题、`blendLarge` 60 题、`bigH` 55 题、`thinH` 53 题、`openH` 47 题、`waveWide` 35 题、`jointSmall` 32 题，其他 54 题。可按此顺序查找原实现，算法的独立增益还需另做对照。余下 79 道改善题不能直接套用 H1 的阶段标签。M2 的完整生成参数、逐题来源及分环节净贡献仍需原记录。

### 可复算的下一份快照

对每题令 `U = min(H0, F1)`。逐题相加为 **135,245**。H1 台账把 H0 至 H1 的 1,829 步按固定顺序拆为下列三项。

| 环节 | 净省 | 严格改善题数 |
| --- | ---: | ---: |
| 新增从零求解器候选 | 0 | 0 |
| 逐题融合 F1 | 1,215 | 518 |
| 在 U 之上采用更短的混合优化候选 | 614 | 367 |

两次改善有 201 题重叠，合计 684 题。F0 至 F1 的 1,702 步全计接续优化，新求解器净贡献为零。不能把 1,702 另加到 H 的 1,829 上，也不能把本表填到 M2。这里的分解是固定顺序的逐题比较，实跑候选可能来自并行路径。

原 Work 后续曾报告 H 为 134,577，其中找回旧程序省 52 步，新搜索省 2 步，随后报告 H 为 **134,576**、F 为 **135,408**，并记录过五份程序按共享中间值重组未再降低 134,577。未取得该批 CSV 和完整来源表，均列为**待复核**。找回后先核旧程序的原始出处，不能把找回的收益计成新搜索。

## 只用原件即可执行的核验

从赛题目录运行。将 `WORK_DIR` 指向保存上述四份 Work CSV 和 `santa-134631-rows.csv` 的私有目录。官方题面放在本地 `data/puzzles.csv`，不要写入 Git。以下只读文件，不调用求解器。

```sh
set -eu
python research/joint-search/audit.py check docs/reports/joint-search --submissions submissions
python - "${WORK_DIR:?set WORK_DIR}" <<'PY'
import hashlib, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, 'research/joint-search')
from audit import crosscheck
from ledger import programs
from choose import rows

w = Path(sys.argv[1])
files = {
    135733: ('joint-hybrid-score-135733.csv', 'b5c79f0bc594914c9ce0a783c7b554cd46c2b751f19e647b185750378731831c'),
    134728: ('joint-hybrid-score-134728.csv', '50e8e240a1f065bb4edaffd71808298780e738a3b8f4dcfaf23a720fce66c267'),
    134631: ('joint-hybrid-score-134631.csv', 'cf666d1f1fb1092db31c0acc7af9ee930bae4f6fb4ef47a8050fcf8e8f21df53'),
    135435: ('joint-fresh-score-135435.csv', 'ab2504d2b2d26424f2c0e41eb2efccf452326baeba0fcc4f678929bc92e154e0'),
}
paths = {n: w / f for n, (f, _) in files.items()}
for n, report in zip(paths, crosscheck(list(paths.values())), strict=True):
    assert report['score'] == n and report['submission_sha256'] == files[n][1]
    print(n, report['validated'], report['max_steps'])
paths.update({136460: Path('submissions/joint-hybrid-score-136460.csv'),
              137137: Path('submissions/joint-fresh-score-137137.csv')})
P = {n: {i: (steps, sha) for i, steps, sha in programs(path)} for n, path in paths.items()}
t = w / 'santa-134631-rows.csv'
assert hashlib.sha256(t.read_bytes()).hexdigest() == 'ce032904c23828d673ac928b23f40430c08f2d2d23723ed78ac85f1394e501ec'
T = rows(t)
G = rows(Path('docs/reports/joint-search/rows.csv'))
assert len(T) == 1000 and T.keys() == G.keys() and all(v.keys() == T.keys() for v in P.values())
matches, gain, totals, links, labels = (Counter() for _ in range(5))
for i, r in T.items():
    h, f, m, y, z = (P[k][i][0] for k in (136460,137137,134728,135435,134631))
    assert h >= P[135733][i][0] >= m >= z and f >= y >= z
    source = next((k for k in (136460,134631,135435,135733) if P[k][i] == P[134728][i]), 'unmatched')
    matches[source] += 1
    gain[source] += h - m
    if source in (134631, 135435):
        labels[r['best_last' if source == 134631 else 'independent_last']] += 1
    u = min(h, y)
    fields = 'base_steps solver_steps fused_steps solver_saved fusion_saved optimizer_saved saved'
    assert [int(r[k]) for k in fields.split()] == [h,h,u,0,h-u,u-z,h-z]
    assert [int(r[k]) for k in ('independent_base','independent_solver_saved','independent_optimizer_saved')] == [f,0,f-y]
    for n, role in ((134631,'best'), (135435,'independent')):
        assert P[n][i] == (int(r[role+'_steps']), r[role+'_sha256'])
        chain = r[role+'_lineage'].split('>')
        start = G[i]['fresh_lineage'].split('>')
        allowed = [start] if role == 'independent' else [start, G[i]['best_lineage'].split('>')]
        assert any(chain[:len(parent)] == parent for parent in allowed)
        parsed = [(name, int(val)) for name, val in (s.split('=') for s in chain)]
        assert parsed[0][0] == r[role+'_root'] and parsed[-1] == (r[role+'_last'], P[n][i][0])
        assert all(a[1] > b[1] for a,b in zip(parsed,parsed[1:]))
        if role == 'independent':
            for j in range(len(start), len(parsed)):
                links[parsed[j][0]] += parsed[j-1][1] - parsed[j][1]
    totals.update(fused=u, fusion=h-u, optimizer=u-z, independent=f-y, overlap=int(h>u>z))
assert totals == dict(fused=135245, fusion=1215, optimizer=614, independent=1702, overlap=201)
assert matches == {136460:333, 134631:576, 135435:12, 135733:13, 'unmatched':66}
assert sum(links.values()) == 1702 and sum(gain.values()) == 1732
assert sum(labels.values()) == 588
print(matches, gain, totals, links, labels, sep='\n')
PY
```

## 缺少原工作区时的最小重建

这是用 [Git 交接参数](../joint-construction.md) 复建搜索流程的**对照**。原 Work 具体参数仍待找回。先冻结 H0/F0，在相同 64 题上独立运行，检验先优化 F 再汇入 H 的价值。代码读取完整输入，未抽到的题原样继承。命令供后续复现任务使用。先运行上面的 Git 归档核对，确认无误后再开始。

```sh
set -eu
d=research/joint-search
o=experiments/m0-rebuild-01
mkdir -p experiments
mkdir "$o"
python "$d/build.py" --cxx g++ --out "$o/tools" reconnect
F=submissions/joint-fresh-score-137137.csv
H=submissions/joint-hybrid-score-136460.csv
run_milestone_probe() {
    python "$d/run.py" data/puzzles.csv "$o/$1.csv" --input "$2" --take 64 --jobs 1 \
        --exe "$o/tools/reconnect" --seed 604717 --params 1620 12 7 4 2 7 310
}
run_milestone_probe freshProbe "$F"
run_milestone_probe hybridProbe "$H"
python "$d/run.py" data/puzzles.csv "$o/union.csv" --input "$H" --input "$o/freshProbe.csv"
python "$d/run.py" data/puzzles.csv "$o/mixed.csv" --input "$o/union.csv" --input "$o/hybridProbe.csv"
for f in freshProbe hybridProbe union mixed; do
    python src/verify.py data/puzzles.csv "$o/$f.csv"
    node "$d/replay.cjs" data/puzzles.csv "$o/$f.csv"
done
```

比较 `H0 → union → mixed` 和 `F0 → freshProbe`。分别列出每题继承、优化或择短的来源。若有一条线没有合法增益，先检查父输入和时间开销，不扩大该线。若两线都有收益，可再用新的小批对照“重复计算与共用运算表”。找不到完整指纹就停在流程复建，不能仅凭总分接近宣称精确复现。

## 给小模型

```text
在 Leonardo-F/kaggle-lab 的 research/santa-roadmap 阅读 competitions/santa-2026/docs/roadmap/milestone.md，先复现 M2（134,728），再核对 H1/F1（134,631/135,435）。从 a578a3d 的两条线分别出发。先找原提交、日志、父哈希与中途题号，用原件核验，缺配方就只做文档里的 64 题流程对照。目标文件只作验收。区分回放、逐题复算和重新生成，列出不匹配题、缺失参数及下一步。逐题保留来源与净贡献，完整结果须 Python 与 BigInt 双回放。不要动 main、joint、默认入口或归档，不推送，不交 Kaggle。
```
