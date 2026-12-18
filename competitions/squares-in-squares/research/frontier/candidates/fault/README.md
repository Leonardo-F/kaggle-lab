# Fault-line gadget DP — self-contained reimplementation and candidates

Task: `task-2` (fault-dp).  Code: `research/frontier/fault_dp.py` (+
`research/frontier/fault_dp_squeeze.py`).  Everything in this directory was
produced from our own baseline layouts only:

* donors: `submissions/rectangular_core-score-22.793335259.csv` — all 1,000
  layouts (no extra donor archives were used in the reported run);
* the public per-puzzle LB snapshot
  `.worktrees/_research/lb_snapshot_rows.json` is used **for comparison only**
  (no coordinates, no layouts are read).  The reference file
  `.worktrees/_research/tools/fault_dp2.py` was read for the *method* only.

## Files

| file | content |
| --- | --- |
| `report.json` | full per-n record (676 n in 325..1000): baseline L0, excess0, DP best f, certified L, gain, modes, gadgets, attempts; summary and diagnostics |
| `n{n:04d}.npy` | 239 certified (n,3) float64 candidates of the DP composition (only where `core.certify_arrays` returned `ok` **and** L < L0) |
| `squeezed/n{n:04d}.npy` | optional second-stage L-BFGS squeeze of the winners (also `core.certify_arrays` accepted, strictly smaller than the input candidate) |
| `report_squeeze.json` | records of the squeeze pass |
| `gadgets.npz` | `G` = 10,084 gadgets after dominance (`G_all` = 107,559 per-key gadgets) |
| `gadgets_key.npz` | per-key gadget table before dominance (107,559 rows) |
| `dp.npz` | DP value table + parent pointers (`dp, PG, PM, PQ`) |
| `*.log` | run logs |

Gadget rows are `(w, h, dm, f, ybr, xtl, donor_index, sym_index)`; donors are
indexed in ascending n order of the baseline.

## Method

`n = K*K + D`, `K = isqrt(n)`.  A box of side `K+f` is built from

* a lower-left continent: integer-lattice unit cells, column heights `a[i]`;
* an upper-right continent: the same lattice shifted by `F = f + (M+2)E`,
  column boundaries `b[i]`;
* a descending chain of `M` gadgets (crops of donor packings): `w x h` cells
  holding `w*h+dm` squares inside `[0,w+f] x [0,h+f]`.  For a donor mapped by
  one of the 8 dihedral maps and a crop `(w,h)`, the overhang of square i is
  `r_i = max(0, xhi_i - w, yhi_i - h)`; `f` is the `(w*h+dm)`-th smallest `r`.
  Free tips: `ybr = min ylo` over selected squares with `xhi > w` (right tip
  bottom), `xtl = min xlo` over selected with `yhi > h` (top tip left).

### 1. Extraction (`extract_gadgets`)

For every donor and all 8 dihedral maps, for `h = 1..min(31, ceil(side))` and
all feasible `w` (`w*h < n`, and count(`r <= 0.97`) > `w*h`), sort the `r <= fmax`
selection (stable, ascending) and emit one row per feasible `dm = 1..min(62, m-w*h)`.
Duplicate `(w,h,dm,ybr-bin,xtl-bin)` keys keep the minimum `f`.
`THR = [0, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0]` (7 bins; bin 6 = tip length >= 1.0,
i.e. "no right/top protrusion" is usable for every `f <= 0.97`).
Dominance: drop a gadget if another has `w'<=w`, `h'<=h`, `dm'>=dm`,
`bins'>=bins`, `f'<=f` (dense 5-D prefix/suffix min table).
Result: **5,124,442 raw rows -> 107,559 per-key -> 10,084 after dominance**
(341 of 1,000 donors contribute at least one gadget; dominated by complex
constructed layouts, e.g. n=918, 991, 983, 805, 751).

### 2. DP (`run_dp`)

State `(cw, ch, d, q)` = columns used, rows used, surplus, ybr-bin of the last
gadget; value = minimum possible `max f`; parent pointers store gadget, seam
mode and previous q.  `dp[0,0,0,6]=0`.

Seam modes between the previous gadget and a new one (new gadget sits below,
`cw`/`ch` increase by `w`/`h` plus the seam gap):

* **0** (corners touch): `ybr_prev >= f_new + E` **or** `xtl_new >= f_prev + E`.
* **Y** (one lattice row between): always safe (since `f < 1`), `ch += h+1`.
* **X** (one lattice column between): the buffer column boundary `t` must be
  an integer with `oy_prev + h_prev + f_prev - F <= t <= oy_prev + min(h_prev, floor(ybr_prev))`.
  The DP requires `min(h_prev, floor(ybr_prev)) + max(f_prev,f_new) >= h_prev + f_prev`
  and `compose` picks `t = oy_prev + min(h_prev, floor(ybr_prev))`.

The reference tool used only `THR[q]` as a lower bound for `ybr_prev` and set
the X buffer boundary to `oy_prev` (valid only when `h_prev + f_prev <= F`).
Here the previous gadget's **actual** `ybr`/`xtl` are read from the parent
pointer, and the X boundary is chosen inside the valid interval.  In this run
no winning chain used seam X (modes are 0 and Y only), so the reported gains do
not depend on that fix.  We also verified that the reference's `dm' >= dm`
dominance loses nothing on our table: exact-`dm` dominance keeps the same
10,084 gadgets, and the max reachable surplus is 32 either way.

### 3. Composition + certification (`compose`, `try_certify`, `solve_n`)

`compose` walks the chain: `F = f + (M+2)E` (E = 1e-9), gadget coordinates are
scaled by `1+1e-11` about their own origin and shifted by `ox + E(1+m)`,
`oy + E(M-m)` (later gadgets sit right and below by >= E at every seam);
continents are integer cells (K*K - sum(w*h) cells) + gadgets
(sum(w*h+dm) squares) = `K*K + D` squares.  The layout is triaged with
`core.triage_ok`, certified with `core.certify_arrays` (official v20 metric on
the exact `repr(float)` text), and saved only if `ok` and `L < L0`.
Materially better states are tried first (`best_states` limit 12); if the best
fails a later state would be tried.  In this run **239/239 attempted states
certified on the first try** (one attempt each).

Progress criterion before certify: only n with `f_best < excess0 - 1e-8` are
attempted (otherwise `L = K + f + (M+2)E` cannot beat `L0`).

## Results (run 2026-12-19, WMAX=31, DMAX=62, FMAX=0.97, n=325..1000)

* DP reachable n (non-square): 334 / 663; `no_state` 329; perfect squares 13;
  95 reachable n have `f_best == excess0` (the DP recovers the baseline
  construction exactly, difference <= 3e-9) and are not attempted.
* **239 certified improvements** (`core.certify_arrays` ok, L < L0),
  **weighted gain 0.049457728** in the contest score
  (`sum((L0-L)/sqrt(n))`), i.e. 22.793335259 -> ~22.743877531.
  111 of them have L-gap > 1e-5 (`clear`), 109 > 1e-4, 104 > 1e-3.
  Max single gain: n=326 (1.97e-3), n=363 (1.87e-3), n=414 (1.75e-3).
* Winning chains use 1-5 gadgets (59 single-gadget, 149 two-gadget, 27 three);
  modes are 0 and Y only.
* vs public per-puzzle target (comparison only, 411 target rows): the DP
  closes 0.0495 of the 0.568 weighted baseline gap on those n; 14 improved n
  match the public target to 6 decimals (smallest remaining gap 2.8e-7); none
  beats the target.
* Timing (single host, 10 cores shared with other agents): extraction 118.7 s
  (all 1,000 donors), DP 38.8 s, compose+certify 235.7 s with 5 workers
  (`--workers 5`); the extraction is dominated by ~1.02M feasible (donor, sym,
  w, h) sorts, the certification by the official v20 interval metric
  (~4 s per puzzle).
* Second stage (`fault_dp_squeeze.py`, rel0=1e-3, rel_min=1e-9, max_iter=3000,
  max_tries=30) is reported in `report_squeeze.json`; see the summary there for
  the extra gain over the DP candidates.

### Diagnostics: why only 334 n are reachable

Reachable surplus is `D <= ~K` for every K (K=18: D<=16, K=26: D<=26, K=31:
D<=32).  A bitset reachability DP ignoring f on the *per-key* table gives the
same limit (max 32, 30 of 62 D values missing): the largest `dm` of any crop is
32 (w=h=31 from donor n=992), and no chain can accumulate more surplus within
the `cw,ch <= K` budget.  Hence every n with `D > ~K` (329 of 663) has no DP
state at all; with our donors the fault-line composition cannot reach the
upper half `K^2 < n < K^2+2K`.

For the 95 reachable non-improved n, `f_best` equals the baseline excess to
< 3e-9, i.e. our baseline layout is already exactly the same fault-type
composition (single-gadget crop); no better chain exists in the gadget table
(possibly because the reference DP merges states only by ybr bin; a finer bin
or real-tip DP state is left as future work, and would only help if a better
chain existed).

## Reproduce

From `competitions/squares-in-squares`:

```bash
# 1. extraction (all 1000 baseline donors, WMAX=31 DMAX=62 FMAX=0.97): ~2 min
../../.venv/bin/python -u -m research.frontier.fault_dp --out research/frontier/candidates/fault --stages extract
# 2. DP over 10,084 dominated gadgets: ~40 s
../../.venv/bin/python -u -m research.frontier.fault_dp --out research/frontier/candidates/fault --stages dp --reuse-gadgets
# 3. compose + official certification with 5 workers: ~4 min
../../.venv/bin/python -u -m research.frontier.fault_dp --out research/frontier/candidates/fault --stages compose --reuse-gadgets --workers 5
# 4. optional squeeze of the winners: ~6 min
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python -u \
    -m research.frontier.fault_dp_squeeze --out research/frontier/candidates/fault --workers 4
```

Notes: step 2/3 reuse `gadgets.npz` and `dp.npz`; step 1 writes
`gadgets_key.npz` (per-key) and `gadgets.npz`.  `--test-n` limits n,
`--donor-nmin/nmax/stride/limit` limit donors, `--extra-donor-dir` can add our
own `.npy` candidate archives as donors (not used here).
