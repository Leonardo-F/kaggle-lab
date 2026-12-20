# V5 Invsqrt round 2 — v3 candidate (2026-12-20)

Target from lead: score <= 167,600 (another ~14.4% below the v1 195,769).
**v3 reaches 167,447.50 on the official 1-shot verifier and 167,447.64 on the
default 64-shot verifier (both PASS)** and is saved below.

## Headline result

| candidate | Q | mean Toffoli | toffoli_equiv | rot | worst err/tol | score | budget |
|---|---:|---:|---:|---:|---:|---:|---|
| v1 (submitted) | 99 | 1718.50 | 1977.47 | 37 | 0.7833 | 195,769.45 | 64-shot |
| v2 | 93 | 1620.49 | 1868.58 | 35 | 0.9175 | 173,778.00 | 64-shot |
| **v3** | **91** | **1592.00** | **1840.08** | **35** | **0.9175** | **167,447.64** | **64-shot PASS** |

v3 removes 14.5% from the v1 score: Q 99 -> 91, T/4 259 -> 248 (rot 37 -> 35),
mean Toffoli 1718.5 -> 1592.0.

v3 receipts: `results/invsqrt_v3_1shot.json` (167,447.50) and
`results/invsqrt_v3_64shot.json` (167,447.64; 200,540,928 shots, 159.6 s with
8 workers); candidate `results/invsqrt_v3.kmb`; builder `circuit_v3.py`.
`circuit_sha256 = 61ffd14092ce105fa6953c9b7159f8b3b8dbeb188263e41a01d10e4bac07e98f`.
worst_x = 973132; rotation_eps = 4.2019216463802534e-13.

v2 receipts are also kept (`results/invsqrt_v2.kmb`,
`invsqrt_v2_1shot.json`, `invsqrt_v2_64shot.json`).
v1 receipts were not touched.

## What changed

1. **Rounded pm1 rows + narrower F=(28,19,8).**
   For a negative shift, the operand slice now also receives the bit just
   below it (`cin = src[-sh-1]`), i.e. the shift rounds up instead of
   truncating.  That changed the best fit from F=(30,20,10) to
   F=(28,19,8): C0 28 bits, C1 18, C2 7 = main word 53 bits; corner error
   0.9175 of tolerance after recentering; F0=28 and weights are offset by
   +2, so the phase frame is 38 bits (rot 35).
2. **Dropped the constant top bit of V0.**
   Every reachable V0 lies in [134,217,743, 268,435,454], so bit 27 is
   always 1.  The table stores V0 - 2**27 (27 bits); a clean qubit is set to
   1 only while assembling the 38-bit phase frame.
3. **Parity moved into the leading-one bit x[21].**
   After normalisation x[21] is 1 for every input.  Swap parity there, free
   flag[0], and address with x[14:22].  Before inverse normalisation the
   parity is swapped back into a reallocated flag qubit.  The builder reuses
   the freed wire in `main`, saving 1 qubit in the peak.
4. **Deferred adders only where they pay.**
   Rows with window length <= 15 use a plain ripple add (carry length <= 13,
   so the Q peak stays 13); longer rows keep the deferred-phase pair
   (`_fd_add` / `_md_add`).  Static Toffoli 1730 -> 1681.
5. **Reordered first Horner step.**
   Order `[9,7,8,4,11,1,5,10,2,6,12,3,0,13]` keeps the same multiset but cuts
   the trimmed row cost from 120 to 118 and max window 16.  Static 1681 -> 1677.

## Files written (only under v5/invsqrt)

- `circuit_v3.py` — self-contained builder for v3, reproduces the exact kmb
  SHA-256 above (verified by rebuilding and hashing).
- `results/invsqrt_v3.kmb`, `results/invsqrt_v3_1shot.json`.
- `results/invsqrt_v2.kmb`, `_v2_1shot.json`, `_v2_64shot.json` (intermediate).
- `notes_v2.md` (this file).

No other files were modified; no commit/push.

## Reproduce

```bash
cd competitions/google-quantum-circuit-compilation
V5_OFFICIAL_ROOT=/path/to/official PYTHONDONTWRITEBYTECODE=1 \
/tmp/qcc-q1-venv/bin/python - <<'EOF'
from pathlib import Path
from v5.invsqrt.circuit_v3 import build_full
from v5.common.official import run_invsqrt
import os, json
p = Path('/tmp/invsqrt_v3.kmb'); build_full().to_file(p, format='kmb')
r = run_invsqrt(p, Path(os.environ['V5_OFFICIAL_ROOT']), shots_per_x=1,
                batch_size=219, max_workers=8)
print(json.dumps(r, indent=2))
EOF
```

V5 unit tests: 14/14 pass after adding `circuit_v3.py`.

## Remaining notes

- Error margin is now 0.0825 of tolerance; 1-shot and 64-shot worst ratio is
  identical (deterministic arithmetic).  Any further accuracy loss must stay
  below 1.0.
- v3 passed both the required 1-shot run and the full default 64-shot run
  (same worst error 0.9175357652383185, 200,540,928 shots, 159.6 s).
- We did not chase the public 62/43-qubit frontier further in this round; the
  next big levers would be the 279-Toffoli unary-iteration lookup (public
  AND-network lookup ~166) and the 206-Toffoli normalisation.
