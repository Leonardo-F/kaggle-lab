# V5 Invsqrt round 3 — v4 candidate (2026-12-20)

Target from lead: <=150,000 (or any >=5% improvement over v3 167,447.64).
v4 improves the score to **165,535.59** (1-shot) / **165,536.71** (64-shot PASS),
i.e. 1.14% below v3 and 15.44% below v1; the 150k target was not reached in
this round.

## Headline

| candidate | Q | mean Toffoli | toffoli_equiv | rot | worst err/tol | score | budget |
|---|---:|---:|---:|---:|---:|---:|---|
| v1 | 99 | 1718.50 | 1977.47 | 37 | 0.7833 | 195,769.45 | 64-shot |
| v3 | 91 | 1592.00 | 1840.08 | 35 | 0.9175 | 167,447.64 | 64-shot |
| **v4** | **91** | **1571.00** | **1819.08** | **35** | **0.9175** | **165,536.71** | **64-shot PASS** |

- v4 receipts: `results/invsqrt_v4_1shot.json` (165,535.59) and
  `results/invsqrt_v4_64shot.json` (165,536.71; 200,540,928 shots; 169.7 s,
  8 workers)
- candidate: `results/invsqrt_v4.kmb`
- builder: `circuit_v4.py` (rebuild reproduces the same SHA-256)
- `circuit_sha256 = 795fcb14eb3b529607ad60e748965d499257434fc31de0752b31d6c56f644455`
- worst_x = 973132; error unchanged from v3 (arithmetic identical, only cleanup cost changed).
- Static Toffoli 1677 -> 1635 (-42), mean 1592.00 -> 1570.99 (-21.0).

## Change

Only one change from v3: in `_md_add` (the deferred-phase adder's inverse), choose
the **smallest** split point that still keeps the measured-carry peak at 13
qubits:

    split = max(1, n_c - 12)     # was (n_c + 1) // 2

For medium windows the old split paid a conditional repair block over ~half the
carry chain; the new split keeps the peak at the same 13 (so Q stays 91) but
shrinks the measured conditional block. This saves 42 static Toffoli.

No numeric, table, address, register or phase changes. v3 receipts unchanged.

## What was tried and rejected this round

- Lowering Q to 92 (split `n_c - 13`, or switching the L=16 rows to plain
  ripple): score 166,666.09 / worse, so Q=91 is the local optimum for this
  deferred-adder layout.
- A v3 with plain ripple on L<=16: Q=92, static 1629.
- Coordinate-descent fits for narrower/F=(28,18,8), F=(28,19,7), F=(27,...):
  best <1 only reached F=(27,20,10) at ratio 0.993 with a wider table, not
  worth it; no narrower-width fit reached the tolerance.
- Dropping one low V0 bit / one phase rotation: error 1.023 (fails).
- 9-bit address (512-entry) fits: lower error but lookup +256 and no useful
  main-bit reduction; rejected.
- Even-shift (no parity) normalization: fit passed only at ~1.008 with a
  62-bit table (vs 53), rejected.
- Row-window order search for the second Horner step: natural order already
  best (286 static, maxL 27); first-step reorder already used in v3.
- T reduction: the report's information-bounded rotation floor is ~32 bits;
  we have 35 rotations; further error polishing is worth <1%.

## Files

- `circuit_v4.py` (new; self-contained builder for v4)
- `results/invsqrt_v4.kmb`, `results/invsqrt_v4_1shot.json`
- v1/v2/v3 receipts untouched. No commit/push.

## Remaining levers (not done)

- The 254-Toffoli unary-iteration lookup and 206-Toffoli normalisation remain
  the two largest non-arithmetic costs; public frontier lookup is ~166.
- A 3-block carry split could lower Q 91 -> ~88, but is a nontrivial rewrite.
- Further table/coefficient co-design (e.g. parity-half scaling or lower-degree
  bases) is the route to the public 62/43-qubit frontier.

V5 unit tests: 17/17 pass after adding `circuit_v4.py`.
