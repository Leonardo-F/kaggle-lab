# V5 DQI clean-room readout prototype (GF(16) + numeric)

Status: **M2 prototype / projection only**.  No full-size (m=4095) circuit has
been built or verified here.  All full-size T/cost numbers below are
projections; the only official-verifier receipts are for the GF(16),
m=15, n=4, l=2 small-domain circuit.

## Files

| file | role |
| --- | --- |
| `field.py` | GF(2^b) arithmetic (Kickmix modulus/primitive), zero-safe inverse |
| `poly.py` | GF(2^b) polynomials, extgcd, inverse modulo a polynomial |
| `classical.py` | clean-room Berlekamp--Massey + Chien/Forney + P-preimage readout |
| `small_circuit.py` | reversible GF(16) circuit (62 qubits, 225 Toffoli-like) |
| `numeric.py` | exhaustive/sampled numerical checks + T projection (`python -m v5.dqi.numeric`) |
| `run_small_check.py` | builds the KMB and runs the unmodified official verifier |
| `results/` | generated JSON receipts and `small_gf16_v1.kmb` |

## Main result: P-preimage readout

With the official convention `S_i = sum_j e_j alpha^((i+1)j)` and
`Lambda(z) = prod_j (1 - alpha^j z)`, `Omega = Lambda * S mod z^n`:

```
e_j = Omega(alpha^{-j}) / Lambda'(alpha^{-j})       at roots
P = Omega * (Lambda')^{-1} mod Lambda               (one-time precompute)
P(alpha^{-j}) = e_j                                 at every root
```

After P is precomputed, each of the m positions needs only:

1. one root test `[Lambda(z) == 0]` (`flip_if_equal`; 12 CCX at b=12),
2. a linear evaluation of P and a mask-bit-controlled CNOT accumulation,
3. a `CZ` conditioned on the root flag (zero Toffoli-like gates),

i.e. **no per-position field inversion**.

Verified numerically by `numeric.py`:

* GF(16), m=15, n=4, l=2: all **23,851** legal error words x 4 masks =
  **95,404/95,404** exact (positions, values, syndrome reconstruction,
  preimage == Forney values, readout phase).
* Full-size official sampler (m=4095, n=70, b=12, r=2016), 32/32 samples:
  exact, preimage matches, phases match the official `sample_shots` phases.
* Stratified full-size errors: 3 random patterns for every weight 0..35
  (108/108 exact, including k=0,1,2,... which the official distribution
  almost never draws).

## Small-domain circuit verified by the original verifier

Built by `small_circuit.py`; SHA-256
`1126687f209b44ddf52ea452ed2b86ed42925889dd2bf29ac88c1211b13123e2`.

* `Q = 62`, `T = 225` Toffoli-like, `num_ops = 3462`, `bits = 65`.
* Toffoli breakdown: `7` GF(16) mults x `9` = 63; inverse-with-scaffold 18;
  zero flag 2 x 4 = 8; weight-one branch 4 x 4 = 16; Chien root tests
  2 x 15 x 4 = 120.  **Readout = 8 CCX per position** (single 4-bit temp
  reused; full-size projection with separate temp is 12 CCX/position).
* Official verifier CLI, small-domain full budget:
  `--m 15 --n 4 --degree 4 --r 6 --num-shots 102400 --batch-size 256`:
  **PASS**, `value_errors=0`, `phase_errors=0`, `eps+=8.6606e-4`,
  `R=1.19126`, `toffoli_count=225`, `num_qubits=62`.
* Exhaustive circuit-level check through the official `verify(...)` with
  `shots=` (all 23,851 words x 4 masks = 95,488 shots after 84 padding):
  **PASS**, 0 value errors, 0 phase errors.

Note: `--num-shots 256` cannot pass Clopper--Pearson at `log2_delta=-128`
even with zero errors (`eps+ = 1 - 2^(-128/256) = 0.2929 >= 1/16`).  The
minimum zero-error shot count is 1,375 (1,536 in multiples of 256).  The
receipt above uses the small-domain default budget 102,400.

## Full-size T projection (no full-size circuit yet)

Kickmix probes measured on this machine: GF(2^12) mul 63 CCX (+12 ancilla),
inverse-with-scaffold 315 CCX, 12-bit equality test 12 CCX,
`gf2_phase_by_product` 0 CCX, `ccz(qubit,qubit,classical bit)` 0 CCX.

Field-operation counts over 32 official full-size samples (mean / shot):

| component | mean field ops | T-equivalent |
| --- | ---: | ---: |
| forward BM (discrepancy+update) | 2252.62 mul + 62.56 inv | 161,623 |
| `Omega = Lambda*S mod z^n` | 2256.44 mul | 142,156 |
| `P = Omega*(Lambda')^{-1} mod Lambda` | 3032.28 mul + 17.94 inv | 196,684 |

Readout projection at m=4095: 4095 x 12 = **49,140** (separate 12-bit temp;
adds ~12 qubits) or 98,280 with the single-temp recompute trick used in the
GF(16) prototype.  `P` precompute assumes `Omega` is already produced by the
front end; if `Omega` also has to be computed, add ~142k T and the readout
trade-off is erased.

Using the historical V3.7 front-end static T (491,928, external reference;
not recomputed here) as a placeholder:

* first-version projection: `Q = 930..957`, `T = 737,752..786,923`
  (`P` preimage = measured field-op equivalent; low end no extra control
  overhead, high end 1.25x); cost at zero-error `R=1.19126`:
  **0.760e12 .. 0.859e12**.
* plan target for comparison: `Q=930..957, T=600k..750k -> 0.62e12..0.82e12`.
  The measured P preimage (196.7k T-equivalent) sits at the high end of the
  earlier 150--260k estimate, so this route is at the edge of the target
  band; the C route (projective frames + batch inversion) needs to cut
  ~100k+ from the front end to get comfortably into 0.62--0.82e12 and
  toward <500e9.

## Reproduce

From the competition directory with the official root extracted:

```bash
export V5_OFFICIAL_ROOT=/path/to/google-verifiable-quantum-circuit-compilation
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python -B -m v5.dqi.numeric
PYTHONDONTWRITEBYTECODE=1 /tmp/qcc-q1-venv/bin/python -B -m v5.dqi.run_small_check
```

Outputs are overwritten under `v5/dqi/results/`:
`dqi_numeric_results.json`, `small_gf16_results.json`,
`small_gf16_official_cli.json`, `small_gf16_exhaustive.json`,
`small_gf16_v1.kmb`.

## Next steps

1. Build the clean-room full-size front end or confirm that its rational
   interpolation output is `(Lambda, Omega)` up to a known constant.  The
   readout projection only wins if `Omega` comes for free.
2. Implement the full-size `P = Omega*(Lambda')^{-1} mod Lambda` circuit and
   measure actual control/uncompute overhead beyond the 196.7k T-equivalent
   field-op count (target <=250k).
3. Run the original verifier at m=4095 on a 4,096-shot sample first, then
   the 102,400-shot default budget.  Until that receipt exists, no full-size
   score is claimed.
4. Revisit C (projective frames + Montgomery batch inversion) only after
   the readout prototype is integrated; target front-end cut ~100--200k T
   to make the 600--750k T band and the <500e9 path plausible.
5. Test Q reduction from 957 toward 930/900; at Q=930 the zero-error
   threshold for 900e9 is T <= 873.5k and for 500e9 T <= 485.3k.
