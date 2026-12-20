# DFTHCSOS 11-bit candidate (new verified best)

**New best: `score = 2,290,606,086.12` (Q=667, T=68,835), original verifier
`PASS` at 1-shot, 4-shot and default 64-shot (254,464 shots).**  This is
7.46% below the J=3 12-bit candidate (2,475,378,857.88) and 9.61% below the
V5 J=2 baseline loader (2,534,009,229.43). It is a real verifier PASS, not a
projection.

## Candidate and resources

- Arrays: [`results/quant11_candidate.npz`](results/quant11_candidate.npz)
  (six submission arrays + 11-bit `angle_words`).
- Builder: [`quant11_candidate.py`](quant11_candidate.py);
  receipts: [`results/quant11_build.json`](results/quant11_build.json),
  [`results/quant11_1shot.json`](results/quant11_1shot.json),
  [`results/quant11_4shot.json`](results/quant11_4shot.json),
  [`results/quant11_64shot.json`](results/quant11_64shot.json).
- Loader: `brot=11`, `batch_size J=3`, `low_bits=6`, `bank_bits=4`,
  `shared_high=False`; 25 ANGLE circuits, max **127 qubits**.
- `angles_toffoli_per_pass=27,689`, ANGLE T=`55,378`, heuristic T=`13,457`,
  **T_total=68,835**, **Q_total=667**, **lambda_eff=49.890202**.
- Official continuous metrics: `error_1=0.00657910`, `error_2=0.01899188`,
  `Lambda=308.721719`, `E_gap=4.057859`, `lambda_eff=49.890202`; all gates
  pass (`error_1/error_2≤0.019`, `Lambda>49.1`, `E_gap>3.92`).
- Receipts: 1-shot PASS 3,976 shots / 11.2 s; 4-shot PASS 15,904 shots / 14.6 s;
  default **64-shot PASS 254,464 shots / 78.3 s**; all score `2,290,606,086.12`.

## How the 11-bit table was obtained (numeric probe, no external data)

Starting point was the official baseline's 12-bit table. Continuous Givens
angles were extracted from the normalized baseline `U` rows, rounded to the
11-bit grid, and one-body rows were re-encoded to the eigenvectors of the
11-bit-submitted `h1'` (this removed a near-degenerate matching jump:
`error_1 0.0627 → 0.0064`).

1. Starting 11-bit table: `error_2=0.025035`.
2. Weight-only L-BFGS: `0.025035 → 0.021313`; restart: `0.020926`.
3. Row-wise discrete angle coordinate descent (exact row-local quadratic
   update, 100 high-gradient rows): `0.020926 → 0.019763`; weight L-BFGS:
   `0.019402`.
4. Second round of 100 row-wise angle updates: `0.019402 → 0.019097`;
   weight L-BFGS: `0.019097 → 0.01899188` (**≤0.019 target**).
5. Re-encoded one-body rows to the final `h1'` eigenbasis and used baseline
   `H2_I` fixed (`W_upper = H2_I − sum_b w`): `error_1=0.006579`,
   `Lambda=308.722`, `E_gap=4.058`, `lambda_eff=49.890`.

No external/legacy solution arrays were used.  The remaining gap to overall
8.0 with the other current tasks is still ~1.053× geometric mean / 1.168×
product; chemistry would need to reach ~1.960e9 with those other costs fixed.

## Reproduce verification

```bash
cd competitions/google-quantum-circuit-compilation
PY=/tmp/qcc-q1-venv/bin/python
$PY -B -m v5.dfthcsos.quant11_candidate --output /tmp/v5-dfthcsos-q11
cd /path/to/official/verifiers
$PY -B dfthcsos/verify.py /tmp/v5-dfthcsos-q11 --salt ""
```

The candidate arrays and 11-bit table are saved, so verification is
deterministic; the angle/weight optimization was a one-off research probe and
its history is recorded in [`results/quant11_summary.json`](results/quant11_summary.json).
