# V5 DFTHCSOS E1 numerical prototype

This directory now contains two slices.  The **continuous E1** result is in
[`results/e1_results.json`](results/e1_results.json) / [`E1_REPORT.md`](E1_REPORT.md):
the `R=9, B=146, C=45` block-dictionary fit ends at `error_2 = 0.24416`, far
above the `0.016` quantization-entry gate.  The post-E1 **weighted-loader**
candidate is the verified result: see the next section and
[`COST_PROBE.md`](COST_PROBE.md).  Neither slice uses legacy modules.

## Current verified best: 11-bit candidate

[`quant11_candidate.py`](quant11_candidate.py) builds the optimized 11-bit
candidate: 25 ANGLE circuits, 127 qubits, Q=667, T=68,835,
**score 2,290,606,086.12**, original verifier **PASS** at 1-shot, 4-shot and
default **64-shot (254,464 shots)**.  See
[`QUANT11_REPORT.md`](QUANT11_REPORT.md),
[`results/quant11_summary.json`](results/quant11_summary.json) and the
`quant11_*.json` receipts.  Numeric gates: `error_1=0.006579`,
`error_2=0.018992`, `Lambda=308.722`, `E_gap=4.057859`,
`lambda_eff=49.890202`.  A follow-up lambda_eff/W/T probe found no material improvement (best W-gradient moved lambda_eff only to 49.869; no new candidate); see [`LAMBDA_PROBE.md`](LAMBDA_PROBE.md).

The previous 12-bit J=3 candidate remains documented in
[`COST_PROBE.md`](COST_PROBE.md): score 2,475,378,857.88 (also 1/4/64-shot
official PASS).  The updated `loader.py` keeps the optional `bit_order`
selection-bit hook (default behaviour unchanged); the 44 tested permutations
all gave the same J=2 cost, so it is not used by either candidate.

## Files

- `bridge.py` — loads the unmodified official verifier packages, FCIDUMP,
  fixed shifts and reference constants via `V5_OFFICIAL_ROOT`.
- `pair_space.py` — constructs the 2,926-dimensional orthonormal symmetric-pair
  operator `G = TEI + shift`, diagonalizes it and computes Frobenius tails.
- `dictionary.py` — block-dictionary parameters `R x B x N` and `R x B x C`,
  analytic gradients (finite-difference checked), Adam fit and true `error_2`.
- `projection.py` — ordinary-QROM Q/T/cost projections from the official
  heuristic cost model, and an optional official-reference-QROM width check.
- `e1.py` — CLI (`spectral`, `fit`, `evaluate`, `gradcheck`).
- `results/e1_spectral.json` — measured pair-spectrum and rank tails.
- `results/e1_results.json` — full E1 result JSON (measured vs projected).
- `results/e1_checkpoint.npz` — deterministic fit checkpoint (`raw_u`, `w`, fit
  history).
- `results/e1_candidate.npz` — compact continuous candidate arrays
  (`raw_u`, `w`, diagnostic `W_upper`); **not** a verifier submission (no
  angles, tree, or circuits).

## Reproduce

From the competition directory, with `V5_OFFICIAL_ROOT` pointing at the
extracted official data directory (the one containing `verifiers/`):

```bash
export V5_OFFICIAL_ROOT=/path/to/official
export PYTHONDONTWRITEBYTECODE=1
PY=/tmp/qcc-q1-venv/bin/python

$PY -B -m v5.dfthcsos.e1 gradcheck
$PY -B -m v5.dfthcsos.e1 spectral --out v5/dfthcsos/results/e1_spectral.json
$PY -B -m v5.dfthcsos.e1 fit --steps 600 --out /tmp/v5-e1-ckpt.npz
$PY -B -m v5.dfthcsos.e1 evaluate \
  --checkpoint v5/dfthcsos/results/e1_checkpoint.npz \
  --measure-qrom --out v5/dfthcsos/results/e1_results.json \
  --candidate-out v5/dfthcsos/results/e1_candidate.npz
```

The fit is deterministic for a fixed seed and took about 3.3 minutes on this
host.  The target eigen-decomposition takes about 8 s when not cached in
`/tmp/v5-e1-target.npz`.  None of these commands writes to the official
directory or to legacy project modules.
