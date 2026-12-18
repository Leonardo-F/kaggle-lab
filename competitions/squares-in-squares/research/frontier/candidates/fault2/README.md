# Fault-line gadget DP — round 2 (baseline `round1/merged_round1.csv`)

Task: `task-4`.  Same code as round 1 (`research/frontier/fault_dp.py`,
`fault_dp_squeeze.py`, `fault_dp_combine.py`); only the baseline/donor pool and
the scan parameters changed.  Donors are our own layouts only (baseline CSV +
self-produced candidate archives); the public per-puzzle snapshot is used for
comparison only (no coordinates).

## What changed vs round 1

* **baseline** = `research/frontier/round1/merged_round1.csv` (certified
  `score_literal = 22.735798820`, 471 improved over the 22.793335259 baseline).
* **donor pool** = for every n the best self-produced layout among the
  baseline CSV and all `.npy` candidates under `research/frontier/candidates/`
  (fault/squeezed, squeeze_all, local, block, closure, ...).  Every donor is
  ours; 1000 layouts, mean side 21.473288.
* **n range** = 2..1000 (round 1 only scanned 325..1000).
* **fmax 0.97 -> 0.99**, **DMAX 62 -> 80**, WMAX 31, `state_limit 12`,
  `min_f_gap 1e-8`.  f<1 keeps every seam derivation valid.
* **THR bins**: two variants were run:
  * `thr7`: `[0, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0]` (round-1 bins) -> `report_thr7.json`
  * `thr9`: `[0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 0.95, 1.0]` -> `v_thr9/report.json`
* **donor-pool freeze**: gadget rows store a donor index.  After extracting,
  the exact donor arrays are written to `donor_pool.npz` and every later stage
  loads that file.  (In the THR9 run the pool was re-read after new squeeze
  candidates appeared, which changed one donor index and made n=809 fail
  `crop overhang ... exceeds chain f`; with the frozen pool that cannot happen
  again.  All certified results are unaffected.)

## Results (all L certified with `core.certify_arrays`, official v20)

| variant | gadgets (raw -> per-key -> dominance) | DP | compose+certify | improved | weighted gain |
| --- | --- | ---: | ---: | ---: | ---: |
| thr7 | 5,954,278 -> 133,554 -> 13,823 | 74 s | 163.8 s | 171 | 0.028788846 |
| thr9 | 5,996,736 -> 177,204 -> 14,088 | 131 s | 474.8 s | 182 | 0.032665857 |
| union DP | | | | 184 | 0.032666329 |

Squeeze post-processing (`fault_dp_squeeze.py`, rel0=1e-3, rel_min=1e-9,
max_iter=3000, max_tries=30, 5 workers):

| variant | attempted | saved | extra gain |
| --- | ---: | ---: | ---: |
| thr7 | 171 | 49 | 0.003442697 |
| thr9 | 182 | 55 | 0.002666073 |

**Combined best per n (DP + squeeze, both variants)**: **184 certified
improvements**, weighted gain **0.035749596** over `merged_round1`
(22.735798820 -> ~22.700049224).  97 have L-gap > 1e-5.
Best source: thr7 104, thr9 20, thr7_sq 30, thr9_sq 30.
Small n (<=324): 48 improved, gain 0.022973; large n: 110, gain 0.012777.

Top combined gains: n=126 (3.17e-3), 177 (2.67e-3), 235 (2.34e-3), 267
(2.31e-3, after squeeze), 291 (2.08e-3), 154 (1.83e-3), 628 (1.42e-3),
301 (1.05e-3), 178 (9.57e-4), 152 (8.87e-4), 920 (8.37e-4).

vs public target (comparison only; 164 of the improved n have a target row):
0 beat the target, 11 are within 1e-6 of it (min gap 4e-9).

Timing: extraction THR9 131.8 s, DP 131.1 s, compose+certify 474.8 s
(5 workers; ran concurrently with a squeeze pass), squeeze 580 s (5 workers).

## Diagnostics

* DP reachable non-square n: 476 / 969.  Reachable surplus D still stops at
  ~K (with fmax=0.99 and the enriched donor pool: K=18 D<=16, K=26 D<=27,
  K=31 D<=34); D>~K remains unreachable because the largest crop surplus in
  the gadget table is ~32.
* 305 reachable n have `f_best == excess0` (within 1e-8): the baseline already
  realises the same fault composition; 171 (thr7) / 182 (thr9) were attempted
  and every attempted state certified on the first try (one attempt each).
* All winning chains use seam modes 0 and Y only (mode X never selected).
* THR9 (finer ybr/xtl bins) is clearly better than THR7: +13 new n, strictly
  better f on 32 n, same f on the rest.

## Files

| file | content |
| --- | --- |
| `report.json` | combined best-per-n report (184 n): L0, L, gain, source, dp/squeeze L per variant, f, modes, target comparison |
| `report_thr7.json` | raw THR7 compose/certify report (999 n scanned) |
| `v_thr9/report.json` | raw THR9 compose/certify report |
| `report_squeeze.json`, `v_thr9/report_squeeze.json` | squeeze pass records |
| `n{n:04d}.npy` | 184 best DP candidates (THR9 copied over THR7 where better) |
| `squeezed/`, `v_thr9/squeezed/` | squeezed candidates (49 + 55) |
| `gadgets.npz`, `gadgets_key.npz`, `dp.npz`, `donor_pool.npz` | THR7 artifacts (top-level) |
| `v_thr9/gadgets*.npz`, `v_thr9/dp.npz`, `v_thr9/donor_pool.npz` | THR9 artifacts |
| `combine_summary.json` | combined short summary |
| `*.log` | run logs |

## Reproduce (from `competitions/squares-in-squares`)

```bash
BASE=research/frontier/round1/merged_round1.csv
EXTRA="--extra-donor-dir research/frontier/candidates"
THR9=0,0.15,0.3,0.45,0.6,0.75,0.9,0.95,1.0

# THR7 (writes candidates/fault2 top level)
../../.venv/bin/python -u -m research.frontier.fault_dp --baseline $BASE $EXTRA \
  --out research/frontier/candidates/fault2 --nmin 2 --nmax 1000 \
  --wmax 31 --dmax 80 --fmax 0.99 --stages extract,dp
../../.venv/bin/python -u -m research.frontier.fault_dp --baseline $BASE $EXTRA \
  --out research/frontier/candidates/fault2 --nmin 2 --nmax 1000 \
  --wmax 31 --dmax 80 --fmax 0.99 --stages compose --reuse-gadgets --workers 5
cp research/frontier/candidates/fault2/report.json research/frontier/candidates/fault2/report_thr7.json

# THR9
OUT=research/frontier/candidates/fault2/v_thr9
../../.venv/bin/python -u -m research.frontier.fault_dp --baseline $BASE $EXTRA \
  --out $OUT --nmin 2 --nmax 1000 --wmax 31 --dmax 80 --fmax 0.99 --thr $THR9 --stages extract,dp
../../.venv/bin/python -u -m research.frontier.fault_dp --baseline $BASE $EXTRA \
  --out $OUT --nmin 2 --nmax 1000 --wmax 31 --dmax 80 --fmax 0.99 --thr $THR9 \
  --stages compose --reuse-gadgets --workers 5

# squeeze both winner sets, then combine
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python -u \
  -m research.frontier.fault_dp_squeeze --out research/frontier/candidates/fault2 --workers 5
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python -u \
  -m research.frontier.fault_dp_squeeze --out research/frontier/candidates/fault2/v_thr9 --workers 5
../../.venv/bin/python -u -m research.frontier.fault_dp_combine --root research/frontier/candidates/fault2
```
