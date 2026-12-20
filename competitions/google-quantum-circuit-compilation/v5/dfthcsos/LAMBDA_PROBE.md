# DFTHCSOS lambda_eff / low-risk probe on quant11

**Outcome: no 5–8% improvement; keep the verified `quant11` candidate at
`score = 2,290,606,086.12`.**  Small lambda_eff-only movement was measured but
not worth a new candidate/receipt.

## Attempts (all on the quant11 checkpoint)

1. **W/H2 analytic gradient (lambda_eff objective).**  Starting from the
   quant11 arrays, L-BFGS on `W_upper` (100 iterations; penalising only
   `E_gap<3.95`) changed:
   `lambda_eff 49.890202 → 49.869331`, `E_gap 4.057859 → 4.054500`,
   `Lambda 308.721719 → 308.717400`.  Re-encoding the one-body rows gives
   `error_1=0.006097`, `error_2=0.01899188`; projected score
   `2,289,647,866` (only −0.042% vs verified 2,290,606,086).  Not promoted.
2. **H2 nullspace with h1' fixed.**  Current X map has rank 2,167/3,900, a
   1,733-dimensional nullspace; optimizing `H2_I` (equivalently W) in that
   nullspace changed `lambda_eff` only `49.890202 → 49.889913`.  Negligible.
3. **Scaling tests.**  `W` or `H2_I` scaled by ±0.5–2% raises lambda_eff
   sharply (e.g. H2×0.98→55.80, ×1.02→55.52); scaling lowercase `w` by 0.99
   sends `error_2` to 0.243.  No safe tradeoff.
4. **Random W search.**  2,000 random perturbations (norms 0.1–10) found no
   point with `lambda_eff<49.80`, `E_gap>3.92`, `Lambda>49.1`.
5. **Loader resweep on final 11-bit table.**  50 J=3 configurations: best
   remains `low=6,bank=4,shared_high=False`, `Tpass=27,689`, width 127,
   Q=667, T=68,835 — the current candidate.  Dropping C=60→59 would save only
   143 heuristic T; naively dropping one column raises error_2 to 0.095–0.279
   (measured), so it cannot preserve the `error_2≤0.019` margin.

No new candidate or verifier receipt was created; the existing
[`results/quant11_candidate.npz`](results/quant11_candidate.npz) and 1/4/64-shot
receipts remain the verified best.  Machine-readable numbers:
[`results/lambda_probe_summary.json`](results/lambda_probe_summary.json).
