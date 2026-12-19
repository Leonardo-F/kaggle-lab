# V5 Invsqrt delta block notes (2026-12-20)

`v5/invsqrt/circuit_full.py` is the first legal (not coarse-only) V5 Invsqrt
prototype.  It keeps the parity-normalised 256-entry quadratic model but
replaces the old V2.10 style of two separate products with a centred
signed-digit Horner chain and a cheap deferred-phase delta block.

## What was built

- **Numerics:** 256-entry degree-2 centred fit (`F0,F1,F2 = 30,20,10`),
  coefficients stored as `C0` (30 bits), `C1` (19 bits), `C2` (9 bits) in one
  58-bit table word.  One recentring pass on `C0` reduces the worst relative
  error from 1.04 to **0.784 of the official tolerance** over all 3,133,452
  inputs (exact integer model; max at x = 708608).
- **Horner:** signed-digit rows `e_i = 2*r_i - 1` (pm1), i.e.
  `V1 = C1 - sum_i e_i shift(C2, ...)`, `V0 = C0 - sum_i e_i shift(V1, ...)`.
  No operand register / Booth selection network; each row is one CNOT
  complement around one addition.
- **Row trimming:** each row only touches `target[max(0, sh):top]` where
  `top` is the highest bit any reachable input can change (computed once from
  the exact integer model).  This cut the Horner cost from 1400 to 968
  Toffolis already at `F=(30,22,12)` and to 884 at `F=(30,20,10)`.
- **Deferred-phase adder pair:** forward rows use `_fd_add` (two carry wires,
  carry measured in the X basis, outcome bits kept); the reverse rows use
  `_md_add` to recompute carries and pay the pending phase debts with
  conditional Zs.  Long windows split the carry chain; at most roughly half
  the carries are alive.  This cuts the qubit peak from 116 to 101 without a
  Toffoli explosion.
- **Normalisation / phase:** multi-controlled-X normalisation with
  measurement-based inverse (206 Toffolis for normalise+restore vs 278 in the
  earlier prototype), and a windowed four-level shift of the 40-bit phase
  frame (252 Toffolis vs 318).
- The deferred-phase adder structure follows the standard measurement-based
  carry technique described in public QCC research notes (leejianrong's
  `quantum-circuit-compilation` `defadd.py`); no public circuit file was
  copied and all coefficients are independently fitted against the V5 target.
  The clean-room rule (no imports of `algorithms/`, `experiments/`, `qcc.py`)
  is kept.

## Measured progression (official 1-shot, all 3,133,452 inputs)

| Build | Q | mean Toffoli | toffoli_equiv | score | worst err/tol |
|---|---:|---:|---:|---:|---:|
| prototype, F=(30,22,12), old norm, no defer | 116 | 1843.0 | 2095.1 | 243,031.33 | 0.481 |
| + alt norm + windowed phase + F=(30,21,11) | 114 | 1654.0 | 1909.8 | 217,712.93 | 0.666 |
| + deferred-phase adder pair | 101 | 1767.0 | 2022.8 | 204,298.46 | 0.666 |
| + recentred F=(30,20,10) (current `build_full`) | **99** | **1718.47** | **1977.44** | **195,766.92** | **0.7833** |

Current `build_full()` official 1-shot result (2026-12-20):

```
status PASS
num_qubits 99
toffoli_count 1718.4733507965018
toffoli_equivalent 1977.44366237136
rotation_count 37
t_count 1.0
rotation_eps 6.513102143405457e-13
worst_error_over_tolerance 0.7833330559045991 (x=708608)
verified_shots 3,133,452
score 195766.92257476464
circuit_sha256 9c6f95c31d34aac60be8e66d170e777d7430bf803556b6e20387cf3f199fdfd1
```

The official **default 64-shot** budget was also run on the same `.kmb`
(`shots_per_x=64, batch_size=256, max_workers=8`, 200,540,928 shots):

```
status PASS
score 195769.45433180328
toffoli_count 1718.4989240999223
toffoli_equivalent 1977.4692356747805
rotation_count 37
worst_error_over_tolerance 0.7833330559045991 (x=708608)
num_qubits 99
verified_shots 200,540,928
wall time 108.2 s
```

Run command (from the competition directory, with `V5_OFFICIAL_ROOT` set):

```bash
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python - <<'EOF'
from pathlib import Path
from v5.invsqrt.circuit_full import build_full
from v5.common.official import run_invsqrt
import os, json
c = build_full(); p = Path('/tmp/invsqrt_probe/final_candidate.kmb'); c.to_file(p, format='kmb')
print(json.dumps(run_invsqrt(p, Path(os.environ['V5_OFFICIAL_ROOT']),
                             shots_per_x=1, batch_size=219, max_workers=8), indent=2))
EOF
```

The 1-shot official run took about 3 s (including process start); the pilot
reference took 5.5 s under the same path.  The default 64-shot run took 108.2 s
with 8 workers.

## Remaining risks / next levers

- Error 0.783 leaves 21.7% of tolerance for rotation synthesis; the default
  64-shot run gave the same worst ratio (0.783333) and PASS, so the seeded
  HMR outcomes did not move the worst margin.
- The public 62-qubit frontier is still far below Q=99/score 195.8k; the next
  largest lever here is the 279-Toffoli table lookup (public blocked lookup is
  about 166) and the ~206-Toffoli normalisation.
- If a 2-bit narrower C0 (F0=29/28) can be fitted within tolerance, Q and
  windows would drop further; our direct fit at F0=29 gave >1 tolerance.
