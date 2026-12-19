# Kaggle Lab 项目进展

更新日期 2026-12-20

| 竞赛 | 当前里程碑 | 进展记录 |
| --- | --- | --- |
| Squares in Squares | 2026-12-19 frontier 重构后，研究最优 **22.691862509**（473 题改善，官方 v20 全量两路认证 1000/1000）；模拟器兼容发布版 **22.691864805** 写入 `latest.json`。未上传 Kaggle。 | [历次方案、得分和复现](competitions/squares-in-squares/docs/progress.md) · [frontier 重构记录](competitions/squares-in-squares/docs/frontier-2026-12-19.md) · [求解器重构验收](competitions/squares-in-squares/docs/refactor-report.md) |
| Google 量子电路编译 | V2.10 Pilot，Kaggle 实测 **5.78100**（参赛者报告），本地预测 **5.810299**。 | [构建与验证](competitions/google-quantum-circuit-compilation/README.md) · [验证范围](competitions/google-quantum-circuit-compilation/docs/progress.md) |
| Santa 2026 · The Elf Calculator | V17 研究最终：独立 **133,345**、历史融合 **132,487**（均 1,000 题本地 Python+BigInt 双回放）；从交接的 137,137 / 136,460 累计省 3,792 / 3,973，距 130,000 还差 3,345 / 2,487。默认 V12；V17 可显式使用 reconnect-multi，一次接续不等于归档成绩，V18 未启动。官方千题独立运行 **155,443 步，1,000/1,000 合法**，较同批只取原有两组省 3,512 步。实验 V13 冻结单跑 **149,718** 步，历史逐题择优 **149,096** 步。实验 V14 冻结后处理 **149,374** 步，新的本地历史逐题择优 **148,792** 步。R22-dev 本地答案优化 **145,709** 步。正式发布指针为 V17 逐题最优 **132,487** 步（唯一维护 CSV `submissions/joint-best-per-puzzle-score-132487.csv`，由全部自产 CSV 逐题取最短，等于 V17 H 线）。 | [V17 接入验收](competitions/santa-2026/docs/v17-src-acceptance.md) · [V18 计划](competitions/santa-2026/docs/roadmap/v18-plan.md) · [V17 最终方案与全部尝试](competitions/santa-2026/docs/v17-2026-12-19.md) · [联合构造与云端交接](competitions/santa-2026/docs/joint-construction.md) · [V15 R22 验收](competitions/santa-2026/docs/v15-r22.md) · [V14 R09 验收](competitions/santa-2026/docs/v14-r09.md) · [V13 R08 验收](competitions/santa-2026/docs/v13-r08.md) · [V12 全量验收](competitions/santa-2026/docs/v12-preview-acceptance.md) · [算法演进](competitions/santa-2026/docs/algorithm-evolution.md) |
