# v54 换起点：F 线独立解作为 v21 起点，逐题取短 131,151 → 131,145

2026-12-27，`research/santa-roadmap`。未改 main / `submissions/latest.json` / 默认版本，未推送。

- 动机：v21 此前一直只从 H 谱系候选出发；独立 F 线 `experiments/v18-src/v17f/r27.csv`
  （133,287，SHA `49774103…6345`）从未作为起始程序跑过完整 pass（只作为 variants 交叉过）。
- 运行：`python3 research/v23-next/lead/v21_pass.py --input experiments/v18-src/v17f/r27.csv
  --outdir experiments/v54-fstart-r27 --time 10 --seed 20261262 --jobs 10
  --variants-jsonl experiments/v48-variants/variants.jsonl`；wall 1,189 s。
- F 线自身 **133,287 → 132,864**（229 题，−423，1,000/1,000 回放）。
- 与现任 131,151 逐题取短：**5 题更短、−6**（`improved.csv`：0096 −2，0257/0300/0750/0761 各 −1），
  得研究候选 **131,145**，最长 290，`src/verify.py` 与 BigInt 1,000/1,000，
  SHA-256 `a96add0ac10344a8d579070f84af1906b42e061b62d3c6a92134fa0ff1c861c6`
  （`experiments/v54-fstart-r27/merged.csv`，`experiments/` 不入库）。
- 判断：换起点能走出不同轨迹，但两谱系在多数题上仍落到同一盆地（与 v55 拼接 0 胜一致）；
  收益 6 步/17 分钟，高于 H 谱系同 seed 轮（2 步）但仍小。接着用从零线 `v19.csv`（137,031）做第三起点（v56）。
- 当前研究候选 **131,145**，距 131,000 还有 145 步（严格低于需再省 146 步）。
