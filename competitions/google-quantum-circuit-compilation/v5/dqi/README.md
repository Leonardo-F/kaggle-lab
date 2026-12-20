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

## Full-size front-end probe (toward task-6; not yet a verified candidate)

`fullsize_frontend.py` ports the historical Schur rational-interpolation front
end into the `v5.dqi.frontend` namespace **for measurement only**; it is not a
clean-room candidate by itself.  `frontend/` is a verbatim copy kept to make
the next integration step runnable without importing the legacy tree.

Measured on this machine (`results/fullsize_frontend_probe.json`):

* forward front end (`samples -> extraction -> affine -> selector ->
  synthesis`): **Q=957, static T=245,964, num_ops=11,711,804**, 95 MB KMB;
  by stage group (earlier stage-level re-sum): extraction 177,310,
  synthesis 58,765, selector 9,889, samples 0.
* four official samples (weights L=27,30,35,28) were simulated through the
  forward circuit; the final 876 qubits hold numerator N (deg D-1) and
  denominator D.  D's roots in GF(4096) are exactly the error positions
  `z=alpha^j`.
* **new algebraic finding:** D and N contain a spurious factor
  `q_L = prod_{t=1,3,5,...; L+t <= 34} QUADS[L+t]` (verified: `q_L | D`,
  `q_L | N`, `deg q_L = 2*ceil((34-L)/2)`, and R=D/q_L has exactly the error
  roots).  After peeling `q_L`, `Omega=N/q_L` satisfies
  `e_j = Omega(z_j)/(z_j R'(z_j) POLY(z_j))`.
* With `P1 = Omega * (z R')^{-1} mod R` (the fixed `1/POLY(z)` factor is a
  per-position classical linear map), all four samples verify P1 at roots,
  mask readout phase, and official phase.  Field-operation count for P1:
  2,365..3,905 quantum-dependent GF(2^12) multiplications + 30..38 inversions
  per shot (0.109M..0.179M T-equivalent at the historical 45-CCX multiply /
  95-CCX inverse prices; mean 134k).
* lower-bound projection if both a P1 circuit and q_L peeling existed:
  `T = 2*245,964 + 134,026 + 45,045 = 670,999`, Q=957, R=1.191
  -> **0.732e12** (0.769e12 with 1.25x P1 overhead), below the 0.868e12
  threshold.  This is a projection only; it excludes EEA control/cleanup
  overhead and q_L selection/division cost.

### Remaining blocker (no verified full-size candidate yet)

1. No circuit for the polynomial modular inverse
   `P1 = Omega * (z R')^{-1} mod R` (degree <=35 extended Euclid).  The
   numerical count above is not yet a gate-level circuit; control/uncompute
   overhead of a reversible EEA is unknown and could be large.
2. `q_L` depends on the error weight L (input-dependent).  D/N must be divided
   by the fixed polynomial q_L and L must be selected from quantum state;
   neither a degree/L circuit nor a proof that a cheap selection exists is
   implemented.  Without peeling q_L, the derivative inverse is not coprime
   to D (`gcd(D, zD'POLY)=q_L`, observed).
3. Only after those two circuits exist can a full-size candidate be built
   and submitted to `verify_submission_dqi.py` (4,096 shots first; the
   hidden-budget 102,400 receipt must then follow).

### Round-2 budget audit (what else would have to change)

`results/readout_budget_audit.json` records the exact arithmetic:

* at Q=957 the verified baseline (mean T=928,860) needs **T <= 795,202**
  (cut 133,659 = 14.39%) to reach 0.8676e12; at current T it would need
  **Q <= 885** (cut 72 from the stage peaks: selector 957, synthesis 946,
  scan 924, extraction 921).
* readout anatomy per position is **110 = root 11 + masked-norm 4 +
  cubic-inverse 68 + dual-phase CCZ loop 27**.  The 68-CCX cubic inverse is
  mask-independent; splitting the 27-CCZ loop per classical mask bit costs
  ~12*27*(1/2)=162 expected CCZ, worse.  So the old readout has no easy
  mask-conditioned discount.
* extraction is 595 pairs/direction x 298 T (`multiply_add` 45 + `inverse_xor`
  95 + two `_scale_base_word` 90 + duplicate `_inverse_phase` 68).  Removing
  the duplicate 68 would save at most 80,920 T (T=847,940, cost 0.925e12,
  still needing Q<=927), and reordering is blocked because
  `_scale_base_word` needs `inverse_factor=norm` alive; not implemented.
* therefore the **P1 = Omega*(zR')^{-1} mod R polynomial modular-inverse
  circuit** remains the required new component; no <=0.868e12 full-size
  change was achieved this round.

## Half-degree Euclid probe (round 4, after public structure clue)

`half_euclid_probe.py` validates a much cheaper formulation on the **unpeeled**
front-end denominator D (so no q_L peeling, no error-weight L selection):

    D(z) = E(z)^2 + z O(z)^2,  E_i = sqrt(D_{2i}),  O_i = sqrt(D_{2i+1})
    D'(z) = O(z)^2
    A E + B O = 1,  Psi = B^2 + z A^2  =>  Psi * D' == 1 (mod D)
    K = N * Psi (mod D),   e_j = K(z_j) / (z_j * POLY(z_j)) at roots

The fixed per-position factor 1/(z*POLY(z)) is a classical scalar (linear
CNOT map), so the scan only needs D for the 11-CCX zero test and K for the
classical-mask phase (the historical `dqi_chien` 11-CCX/position pattern is
45,045 T for all 4,095 positions).

Verified on 4 official full-size samples (weights 27,30,35,28),
`results/half_euclid_probe.json`:

* D=E^2+zO^2, gcd(E,O)=1, Psi*D'=1 mod D, K values == Forney values at all
  roots, and mask readout phases == official phases: **4/4 pass**.
* Measured field-operation counts (old 45-CCX multiply / 95-CCX inverse):
  **half-degree extgcd 45,835 T-equivalent** per forward shot (mean; 1007 mul
  + 19 inv, 952+18 for even L) — essentially the public 44,470 T scale.
  Naive K = N*Psi mod D adds 105,412 T-equivalent (2,400 field mults).
* Naive projection: 2*(245,964 + 45,835 + 105,412) + 45,045 = **839,468 T**,
  Q=957 -> **0.916e12** (better than 1.0134e12, still above the 0.877e12
  target).  If the K product is replaced by a transposed/evaluation product
  (~12k T, public outer-prefix scale), total falls to **~652,600 T ->
  ~0.71e12**, which would clear 8.0 (assuming comparable control overhead).

### Remaining blockers (not implemented)

1. No reversible half-degree EEA circuit yet.  The numeric extgcd is
   45.8k T-equivalent, but the circuit needs data-dependent pivot/degree
   routing (public half-Euclid uses 17 fixed two-elimination blocks,
   barrel shifts and cswap routing); not synthesized here.
2. Space: the old 876-qubit state is N(37 words)+D(36 words); after the
   linear D -> (E,O) split there is no 35-word zeroed workspace to grow
   the cofactor pair (A,B) in place.  The public Q=889 design starts from
   a different 70-word state (first 35 = omega, last 35 zero for
   cofactors).  Adopting half-Euclid likely requires a new front-end
   layout, not just replacing the old scan.
3. The transposed K = N*Psi mod D (avoiding the 2,400-mult naive product)
   is also not implemented; without it the naive half-Euclid path only
   reaches ~0.916e12.

## Minimal reversible generic half-Euclid prototypes (round 5)

`half_euclid_small.py` builds and simulates two reversible generic-branch
Bezout circuits (`results/half_euclid_small_results.json`):

| circuit | field | model | Q | T | checked |
| --- | --- | --- | ---: | ---: | --- |
| linear `A E + B O = 1` (deg E=O=1) | GF(16) | 4 mul + 1 inv | 44 | 54 | all 61,200 generic inputs, 0 bad, ancilla 0 |
| 2-elimination quadratic (deg E=2, O=1) | GF(16) | 6 mul + 3 inv | 80 | 108 | 2,000 random generic, 0 bad, ancilla 0 |
| linear | GF(4096) | 4 mul + 1 inv | 168 | 567 | 2,000 random generic, 0 bad, ancilla 0 |
| 2-elimination quadratic | GF(4096) | 6 mul + 3 inv | 348 | 1,323 | 2,000 random generic, 0 bad, ancilla 0 |

Details:

* linear: `Delta=o1*e0+e1*o0`, `A=o1/Delta`, `B=e1/Delta` (all 61,200
  inputs with e1,o1 not both 0 and Delta!=0 tested, inputs restored, every
  ancilla measured to 0);
* quadratic: `q1=e2/o1`, `r1=e1+q1*o0`, `q2=o1/r1`, `r3=o0+q2*e0`,
  `A=q2/r3`, `B0=1/r3`, `B1=q1*A`; verified `A E + B O = 1` and inputs
  restored/ancilla 0;
* cost matches 9 T per GF(16) multiply and 18 per inverse (54 = 4*9+18;
  108 = 6*9+3*18); GF(4096) uses 63/315 (567, 1323); all cleanup is
  `del_gf2_*` measurement-based at 0 extra T.

Still missing: (a) **pivot/degree routing** for the full degree-17 half-Euclid
(these prototypes assume the generic top coefficients are nonzero and no
pivot drops; the quadratic circuit would need conditional degree swaps);
(b) the 70-word workspace layout needed to run it on the full state
((N,D) currently uses 73 words, so the (A,B) cofactors have no zeroed
home); (c) transposed K product.

## Round-3 engineering route audit (blocked)

Recorded in `results/round3_engineering_audit.json`.

* Target 0.88579e12 at Q=957 requires T <= 811,896.  Removing all 1,330
  `_inverse_phase` calls in `invert_extension` would save 90,440 T
  (T=838,420, Q<=941.74 needed); the extraction-only 80,920 T saving gives
  T=847,940 (Q<=936.44 needed).  Both still require Q reduction.
* **Cannot delete `_inverse_phase` as-is:** a small 24-bit-extension circuit
  test (8 random inputs) gives correct values after skipping it, but the
  phase is wrong on 7/8 inputs.  `_inverse_phase` computes `<bits, norm>`
  after HMR(norm) using only inverse_norm; no cheaper replacement found.
  Reusing the earlier cubic cofactors would require adj(inverse_norm)
  (3 quartic macs = 27 T) plus a 4-bit inverse, leaving no meaningful gain
  over the 68 T being removed.
* **Q peaks (measured, v5 port):**
  - selector 957 = 876 state + 48 four-word state + 12 inverse target +
    21 cubic-inverse workspace (5 four-bit words + 1 scratch).
  - synthesis 946 = 876 state + 1 flag + 24 scale product + 12 norm +
    12 inverse_norm + 21 cubic workspace.
  - scan 924, extraction 921.
  To reach <=941 one must remove 16 from selector and 5 from synthesis.
  For synthesis there is a promising free reordering (swap frame/product,
  HMR and free product *before* `invert_extension`, then correct with
  value^{-1} and the new frame): estimate Q 946 -> 922, no T change — not
  built/verified yet.  For selector no safe allocation removal was found:
  the four state words are all required by the reversed selector loop;
  the determinant relation det=u*t+v*s is not constant (checked on random
  GF(16) runs), so one word cannot be derived for free; the cubic workspace
  cannot drop from 21 to 5.
* **Blocked:** without a <=17-qubit cubic workspace, a <=12-qubit selector
  inverse, or a fundamentally smaller selector state, the Q<=941 route does
  not close.  Next actionable option remains a new 70-word front end +
  transposed half-Euclid, or a custom low-workspace 12-bit inverse.

### Full-size historical baseline reproduced (control, not the target)

The ported front end plus the ported historical readout builds the complete
circuit (`fullsize_frontend.build_full_baseline`, 414 s, 542,881,010 bytes in
`/tmp`): **Q=957, static T=942,378, num_ops=63,904,669**, SHA-256
`49e65ae7c58115fb4d4cacae0edaa3fc8fdcb73812fd2d5e9a04022d36720baa` — byte-identical
to the historical V3.7 DQI pilot.  A 1,536-shot official run at
`--m 4095 --n 70 --degree 12 --r 2016` returned **PASS** with
`value_errors=0`, `phase_errors=0`, `toffoli_count=928,861.74`,
`max_toffoli_count=942,378`, `num_qubits=957` (about 20 s, one worker;
receipt: `results/full_old_verify1536.json`, static resources:
`results/full_old_static.json`).  The full **102,400-shot default-budget run**
also returned **PASS**: `value_errors=0`, `phase_errors=0`,
`toffoli_count=928,860.34`, `num_qubits=957`, **score 1,013,400,295,213.0432**,
`eps+=8.6606e-4`, `R=1.19126` (`results/full_old_verify102400.json`; about
3.5 minutes with two workers).  This is the byte-identical historical V3.7
circuit, so it is a verified full-size baseline but **not** yet the
≤0.868e12 target; replacing the readout is what the P1/q_L work above is for.
