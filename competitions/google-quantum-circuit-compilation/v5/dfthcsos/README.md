# V5 DFTHCSOS E1 numerical prototype

This directory now contains two slices.  The **continuous E1** result is in
[`results/e1_results.json`](results/e1_results.json) / [`E1_REPORT.md`](E1_REPORT.md):
the `R=9, B=146, C=45` block-dictionary fit ends at `error_2 = 0.24416`, far
above the `0.016` quantization-entry gate.  The post-E1 **weighted-loader**
candidate is the verified result: see the next section and
[`COST_PROBE.md`](COST_PROBE.md).  Neither slice uses legacy modules.

## Post-E1 weighted-loader candidate

[`baseline_j3_candidate.py`](baseline_j3_candidate.py) rebuilds the official
baseline's unchanged 12-bit table and six factorization arrays with a J=3,
low=3/bank=6, shared-high loader: 25 ANGLE circuits, 123 qubits, Q=670,
T=74,939, **score 2,475,378,857.88**.  Original verifier receipts: 1-shot,
4-shot and default **64-shot (254,464 shots) PASS** — see
[`results/cost_probe_summary.json`](results/cost_probe_summary.json) and
[`COST_PROBE.md`](COST_PROBE.md).  The updated `loader.py` keeps the optional
`bit_order` selection-bit hook (default behaviour unchanged); the 44 tested
permutations all gave the same J=2 cost, so it is not used by this candidate.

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
