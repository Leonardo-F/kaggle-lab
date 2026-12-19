# V5 clean-room

Implementation of the three-task V5 design in [../docs/v5-cleanroom-plan.md](../docs/v5-cleanroom-plan.md).
V5 never imports the legacy `algorithms/`, `experiments/`, or `qcc.py` modules; the
import-hygiene test enforces that.

```bash
cd competitions/google-quantum-circuit-compilation
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python -B \
  -m unittest discover -s v5/tests -t . -p 'test_*.py' -v
```

Current slice (M1):

- `v5/spec.py` — frozen official contract constants and verifier SHA-256 checks.
- `v5/common/cost.py` — official task cost formulas and `overall_score`.
- `v5/common/official.py` — subprocess wrapper for the unmodified official verifier.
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
  `worst_error/tolerance=0.7833`). Receipts under `v5/invsqrt/results/`.
- **DQI**: `v5/dqi/` — GF(16) small-domain reversible circuit PASS under the
  original verifier (102,400-shot CLI and 95,488-shot exhaustive); P-preimage
  readout verified 95,404/95,404. Full-size is projection only
  (`0.76–0.86e12`). A ported historical-structure full-size baseline was also
  reproduced and passed the original 102,400-shot verifier with
  `score=1,013,400,295,213.04` (`Q=957`, static T=942,378; byte-identical to
  the old V3.7 circuit, so it is a control, not a new V5 candidate). New
  `P1 = Omega*(zR')^{-1} mod R` readout after peeling the error-weight factor
  `q_L` projects `0.732–0.769e12`; the P1 inverse circuit and q_L peeling
  circuit are still missing.
- **DFTHCSOS**: `v5/dfthcsos/` — E1 spectral-block numeric prototype **failed
  the continuous gate**: `error_2=0.244` vs `0.016`. Spectral tails and the
  J=13 resource correction (projected `0.588e9` at λ=49.301) are recorded in
  `v5/dfthcsos/E1_REPORT.md`; no candidate circuit yet.
  Fallback **legal V5 candidate** (first result): `baseline_candidate.py`
  rebuilds the official baseline's 12-bit angle table with the V5 XOR loader
  (38 circuits x 2 words, 118 qubits max). Q=658, T=78,113, angle T=64,356;
  original verifier 1-shot PASS, `score=2,534,009,229.43` (and an earlier
  64-shot run of byte-identical circuits also PASS with the same score).
  The 64-shot receipt still needs to be re-saved after the machine contention
  clears; see `v5/dfthcsos/results/baseline_loader_v1_*.json`.

### Current verified V5 combination

Using the Invsqrt 64-shot receipt, the DFTHCSOS baseline-loader 1-shot receipt
and the full-size DQI historical-structure baseline receipt:

| task | cost |
| --- | ---: |
| invsqrt | 195,769.4543 |
| dqi | 1,013,400,295,213.04 |
| dfthcsos | 2,534,009,229.43 |
| **overall** | **6.9712** |

This is above the mainline V3.7 record (6.43211) but below the 7.34171 V4
historical best and below the V5 gate. A ~14.4% reduction in one task (or
~5% in each of three) closes the gap.
