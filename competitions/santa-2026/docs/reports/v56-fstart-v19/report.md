# v56 第三个起点：从零线 v19 作为 v21 起点，逐题取短 131,145 → 131,139

2026-12-27，`research/santa-roadmap`。未改 main / `submissions/latest.json` / 默认版本，未推送。

- 起点：`experiments/v19-full/v19.csv`（137,031，SHA `4bd4c2ce…0621`，与 H 谱系结构差异最大的自产从零解）。
- 运行：`python3 research/v23-next/lead/v21_pass.py --input experiments/v19-full/v19.csv
  --outdir experiments/v56-fstart-v19 --time 10 --seed 20261266 --jobs 10
  --variants-jsonl experiments/v48-variants/variants.jsonl`；wall 1,091.5 s。
- 从零线自身 **137,031 → 134,117**（800 题，−2,914，1,000/1,000 回放）。
- 与现任 131,145 逐题取短：**5 题更短、−6**（`improved.csv`：0812 −2，0383/0749/0951/0999 各 −1），
  研究候选 **131,139**，最长 290，`src/verify.py` 与 BigInt 1,000/1,000，
  SHA-256 `cb7b4aba0556df8e5696ff20c935f6a4f96b7bc6ca3b795d80f072c72817481a`
  （`experiments/v56-fstart-v19/merged.csv`，`experiments/` 不入库）。
- 判断：三个谱系（H、F、从零）各自退火后逐题取短，每换一个新起点约 −6；
  这与 v55 的「同盆地」结论一致——不同起点只在少数题上落到更短的盆地。
  当前研究候选 **131,139**，距 131,000 还有 139 步（严格低于需再省 140 步）。
