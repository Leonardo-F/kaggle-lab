# V5 clean-room

Final state (M4, 2026-12-20): the three-task V5 design in
[../docs/v5-cleanroom-plan.md](../docs/v5-cleanroom-plan.md), accepted at local
combined score **7.64903** (> 7.34171 gate; >=8.0 target not reached).  How to
rebuild/verify is in [REPRODUCE.md](REPRODUCE.md); exploration and negative
results are in [../docs/v5-results.md](../docs/v5-results.md).  V5 never imports
the legacy `algorithms/`, `experiments/`, `benchmarking/` or `qcc.py` modules
(import-hygiene test); that old runtime was removed from the current tree in M4.

```bash
cd competitions/google-quantum-circuit-compilation
PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s v5/tests -t . -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 python -B -m v5.cli gate
```

Key modules:

- `v5/spec.py` — frozen official contract constants and verifier SHA-256 checks.
- `v5/common/cost.py` — official task cost formulas and `overall_score`.
- `v5/common/official.py` — subprocess wrappers for the unmodified official verifier.
- `v5/cli.py` — `build | verify | score | gate` runtime entry.
- `v5/gate.py` — validate the default-budget receipts and recompute the score.
- `v5/invsqrt/model.py` — numerical model for the V5 Invsqrt phase oracle:
  256-entry quadratic table (7 mantissa bits + parity, 14 residual bits) with
  phase integer scale `2**40`. Full-domain (`x = 1..3,133,452`) max |error| /
  tolerance = 0.627.

To run the official verifier wrapper set `V5_OFFICIAL_ROOT` to the extracted
official data directory (the directory containing `verifiers/`).

## Status (2026-12-20)

- **Invsqrt**: `v5/invsqrt/circuit_full.py` — first legal V5 circuit; original
  verifier PASS at 1-shot (`score 195,766.92`) and default 64-shot
  (`score 195,769.45`, `Q=99`, mean Toffoli 1718.5, 37 rotations,
  `worst_error/tolerance=0.7833`).
  **v5 best** (`v5/invsqrt/circuit_v5.py`, 3-block carry split): default
  64-shot PASS `score=163,945.58`, `Q=89`, mean Toffoli 1594.0,
  `toffoli_equivalent=1842.09`, 35 rotations, `worst_error/tolerance=0.9175`;
  1-shot 163,944.80. v4 was 165,536.71 (Q=91), v3 167,447.64, v2 173,778.00.
  Receipts under `v5/invsqrt/results/`.
- **DQI**: `v5/dqi/` — GF(16) small-domain reversible circuit PASS under the
  original verifier (102,400-shot CLI and 95,488-shot exhaustive); P-preimage
  readout verified 95,404/95,404. Full-size is projection only
  (`0.76–0.86e12`). A ported historical-structure full-size baseline was also
  reproduced and passed the original 102,400-shot verifier with
  `score=1,013,400,295,213.04` (`Q=957`, static T=942,378; byte-identical to
  the old V3.7 circuit, so it is a control, not a new V5 candidate). The
  half-Euclid Psi route (even/odd Bezout, `Psi*D' ≡ 1 mod D`) numerically
  removes the q_L problem (4/4 full-size samples) and projects 0.916e12 naive /
  0.71e12 with transposed K; the reversible half-EEA, 70-word layout and
  transposed K are still missing.
- **DFTHCSOS**: `v5/dfthcsos/` — E1 spectral-block numeric prototype **failed
  the continuous gate**: `error_2=0.244` vs `0.016`. Spectral tails and the
  J=13 resource correction (projected `0.588e9` at λ=49.301) are recorded in
  `v5/dfthcsos/E1_REPORT.md`; no candidate circuit yet.
  **Current best legal V5 candidate** (`quant11_candidate.py`): 11-bit angle
  table (weight L-BFGS + row-wise discrete angle optimization), J=3,
  low=6/bank=4, 25 ANGLE circuits, 127 qubits max; Q=667, T=68,835 (angle
  55,378 + heuristic 13,457), λeff=49.890; error_1=0.00658, error_2=0.01899,
  Λ=308.722, E_gap=4.058; original verifier 1-shot, 4-shot and default
  64-shot PASS, `score=2,290,606,086.12`. Previous J=3 12-bit candidate was
  2,475,378,857.88; the J=2 loader candidate was 2,534,009,229.43.

### Current verified V5 combination (v4)

Using the Invsqrt v5 64-shot receipt, the DFTHCSOS 11-bit candidate 64-shot
receipt and the full-size DQI historical-structure baseline receipt
(`v5/results/combined_v4.json`, `v5/results/gate_v4.json`):

| task | cost |
| --- | ---: |
| invsqrt | 163,945.5788 |
| dqi | 1,013,400,295,213.04 |
| dfthcsos | 2,290,606,086.12 |
| **overall** | **7.64903** |

This is above both the mainline V3.7 record (6.43211) and the 7.34171 V4
historical best / V5 gate. **Caveat:** the DQI entry is still the ported
historical-structure baseline (a verified control), not a new V5 readout;
the new DQI readout (half-Euclid Psi) is numerical-only (4/4 full-size) with a
small reversible Bezout prototype; it is not a full-size circuit. Reaching >=8.0
would need another 1.144x product improvement (DQI <=0.886e12, chemistry
<=2.002e9, or Invsqrt <=143.3k with the other two fixed).
