# V5 Invsqrt round 4 — v5 candidate (2026-12-20)

Target from lead: ideally <=158,000 (-5% from v4 165,536.71), as much as possible.
v5 reaches **163,944.80** (1-shot) / **163,945.58** (64-shot PASS): 0.96% below v4,
16.26% below v1.  The 5% goal was not reached; Q 91 -> 89 via a 3-block deferred
adder.

## Headline

| candidate | Q | mean Toffoli | toffoli_equiv | rot | worst err/tol | score | budget |
|---|---:|---:|---:|---:|---:|---:|---|
| v1 | 99 | 1718.50 | 1977.47 | 37 | 0.7833 | 195,769.45 | 64-shot |
| v3 | 91 | 1592.00 | 1840.08 | 35 | 0.9175 | 167,447.64 | 64-shot |
| v4 | 91 | 1571.00 | 1819.08 | 35 | 0.9175 | 165,536.71 | 64-shot |
| **v5** | **89** | **1594.00** | **1842.09** | **35** | **0.9175** | **163,945.58** | **64-shot PASS** |

- v5 receipts: `results/invsqrt_v5_1shot.json` (163,944.80) and
  `results/invsqrt_v5_64shot.json` (163,945.58; 200,540,928 shots; 160.6 s,
  8 workers)
- candidate: `results/invsqrt_v5.kmb`
- builder: `circuit_v5.py` (rebuild reproduces the same SHA-256)
- `circuit_sha256 = 9efa8190749245379b648c4a7605c78f78a02551087303c2eff6ddcd0a033660`
- worst_x = 973132; numeric error unchanged (0.9175 of tolerance).
- Static Toffoli 1635 -> 1681 (+46), mean 1571.00 -> 1593.99 (+23.0).
- Q 91 -> 89 is worth ~2x1830; the +23 mean Toffoli costs ~23x89, net gain 1,592.

## What changed: 3-block carry split

`_md_add` now has a 3-block sibling `_md_add3` (two measured boundary carries,
two conditional carry-repair blocks).  Per-window split choices:

| window L | old (v4) | v5 |
|---:|---|---|
| 27 | 2-block split 13 (peak 13) | **3-block (9,16)** (peak 11) |
| 23 | 2-block split 11 (peak 13) | **3-block (9,12)** (peak 11) |
| 14..21 | 2-block split L-14 (peak 13) | **2-block split L-12** (peak 11) |
| <=13 | plain ripple | plain ripple (unchanged) |

The Horner peak becomes 78 + 11 = 89.  The phase frame is also 89
(26 + 52 + topbit + head10), so Q stops at 89; a Q=88 configuration would not
help unless the phase frame shrinks too.

`_md_add3` was first validated on random operands for m=18..29: target
restored exactly and all shot phases identical (phase 0), then the full
official 1-shot verifier passed.

## Tried and rejected

- 3-block for L>=23 only, threshold L<=15 (candidate9): Q=90, static 1671,
  score would be ~164.9k (worse than v5 because L=14 ripple rows peak at
  base+12=90).
- 2-block split with target peak 12 (Q=90): mean cost lower but Q=90; worse.
- 4-block split was not implemented; at this point the phase frame (89) is
  the Q floor for any further Horner peaks <= 11.

## Files

- `circuit_v5.py` (new; self-contained builder for v5, includes `_md_add3`)
- `results/invsqrt_v5.kmb`, `results/invsqrt_v5_1shot.json`
- v1-v4 receipts untouched. No commit/push.

V5 unit tests: 17/17 pass after adding `circuit_v5.py`.

## Remaining levers

- Phase frame peak 89 is now a hard Q floor without changing the phase
  implementation (e.g. cyclic/folded phase or a clever constant-top-bit
  phase merge).
- Lookup 254 + normalisation 206 remain the big Toffoli blocks; a public-style
  AND-network lookup could cut ~100.
- 4-block carries could get Horner peak <=10 but would not lower Q below 89
  without also reducing the phase frame.
