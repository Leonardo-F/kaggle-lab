# DFTHCSOS post-E1 cost probe (J=3 12-bit candidate)

> Historical: superseded by the verified 11-bit candidate in [`QUANT11_REPORT.md`](QUANT11_REPORT.md) (score 2,290,606,086.12).

**Result: legal, officially verified candidate at `score = 2,475,378,857.88`
(Q=670, T=74,939), 1-shot, 4-shot and default 64-shot official `PASS`.  This is 2.31% below
the V5 J=2 baseline-loader candidate (2,534,009,229.43).** The overall V5
combination becomes **7.02578** with the currently recorded Invsqrt and DQI
costs, so it does not close the 7.34171 gate by itself and the chemistry target
(≤2.17e9) was not reached; per the task instruction this is the stopping point.

## Candidate

- Builder: [`baseline_j3_candidate.py`](baseline_j3_candidate.py).
- Input factorization/angle table: official baseline 12-bit table and six
  arrays **unchanged**; numerical metrics are therefore exactly the baseline
  values (`error_1=0.00318520`, `error_2=0.01863957`, `Lambda=308.455940`,
  `E_gap=3.965477`, `lambda_eff=49.301369`).
- Loader: `batch_size J=3`, `brot=12`, `low_bits=3`, `bank_bits=6`,
  `shared_high=True`; 25 ANGLE circuits, all 123 qubits (≤128).
- Receipts (all saved beside this file):
  - [`baseline_loader_j3_build.json`](results/baseline_loader_j3_build.json):
    built in 16.1 s; `angles_toffoli_per_pass=30,591`,
    `T_total=74,939`, `Q_total=670`; projected cost at baseline `lambda_eff`
    `2.47537885788e9`.
  - [`baseline_loader_j3_1shot.json`](results/baseline_loader_j3_1shot.json):
    original verifier `PASS`, 3,976 shots, 37.5 s.
  - [`baseline_loader_j3_4shot.json`](results/baseline_loader_j3_4shot.json):
    original verifier `PASS`, 15,904 shots, 45.8 s.
  - [`baseline_loader_j3_64shot.json`](results/baseline_loader_j3_64shot.json):
    original verifier `PASS`, 254,464 shots (default budget), 217.4 s.

Resource split from the official receipt: heuristic T = 13,757, ANGLE T =
61,182 (30,591 per pass), Q = 90 heuristic persistent + 36 word registers +
544 shared temporary = 670; all 25 circuits are 123 qubits.

## Loader/config probe

- J=2 baseline loader: `Tpass=32,178`, Q=658, `T=78,113`, score 2.534009e9.
- J=3 sweep found `(low=3, bank=6, shared_high=True)`: `Tpass=30,591`,
  width 123, Q=670, score 2.475379e9. Other top J=3 configs were worse;
  J=4 (`Tpass≥56,173`) and J≥5 were worse after the Q increase.
- Per-circuit selection among top configs gave **no** saving over the best
  fixed config (sum of per-circuit minima equalled the fixed best).
- 44 random selection-bit permutations (`bit_order` in `loader.py`) all gave
  the same `Tpass=32,178`; `bit_order` is retained as an optional hook
  (default behaviour unchanged) but did not reduce cost.
- 11-bit probe (stopped as instructed): continuous-angle extraction allowed
  re-encoding one-body rows to the submitted 11-bit `h1'` eigenbasis, dropping
  `error_1` from 0.06268 to **0.00645**; however `error_2` remained
  **0.02504**, and a weight-only L-BFGS refit only reached **0.02131** (still
  >0.020). Even if it had passed, the best 11-bit J=3 loader projected
  2.263e9 (λ=49.3), still above the 2.17e9 target. No 11-bit circuit was built.

## Reproduction

```bash
cd competitions/google-quantum-circuit-compilation
PY=/tmp/qcc-q1-venv/bin/python
ROOT=/path/to/official
$PY -B -m v5.dfthcsos.baseline_j3_candidate \
  --official-root "$ROOT" --output /tmp/v5-dfthcsos-j3
cd "$ROOT/verifiers"
$PY -B dfthcsos/verify.py /tmp/v5-dfthcsos-j3 --shots-per-address 4 --salt ""
# default 64-shot: omit --shots-per-address
```

No git commit or push was made.  Only `v5/dfthcsos/` and `/tmp` were written.
