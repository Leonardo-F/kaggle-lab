# Fault-line gadget DP — round 3 (baseline `round2b/merged_round2b.csv`)

Same code (`research/frontier/fault_dp.py`, `fault_dp_squeeze.py`) and the
round-2 winning configuration (THR9).  Donors are our own layouts only; the
public snapshot is comparison only.

## Configuration

* **baseline** = `research/frontier/round2b/merged_round2b.csv`
  (side sum 22.699788945; 473 improved over 22.735798820).
* **donors** = best self-produced layout per n among the baseline CSV and all
  `.npy` candidates under `research/frontier/candidates/` (frozen to
  `donor_pool.npz` after extraction; 1000 layouts).
* n = 2..1000, WMAX = 31, **DMAX = 80, FMAX = 0.99**,
  **THR = [0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 0.95, 1.0]** (9 bins),
  state_limit 12, min_f_gap 1e-8.
* pipeline: extract -> dominance -> DP -> (best f states, f_best < excess0-1e-8)
  -> compose -> `core.certify_arrays` -> squeeze post-processing.

Gadget table: 5,995,688 raw rows -> 173,848 per-key -> 14,819 after dominance.
DP: 133.5 s, 95,987 finite states, reachable (non-square) n = 476 / 969.

## Results

* **65 certified improvements** (`core.certify_arrays` ok, L < L0, first state
  certified on the first try), **DP weighted gain 0.003096071**
  (22.699788945 -> 22.696692874).
* **Squeeze** (`fault_dp_squeeze.py`, rel0=1e-3, rel_min=1e-9, max_iter=3000,
  max_tries=30, 5 workers, 221.9 s): 35 / 65 saved, **+0.000280926**.
* **Total round-3 gain 0.003376997** -> side-sum estimate **22.696411948**
  (65 n; 51 have L-gap > 1e-5, 34 > 1e-4).
  Small n (<=324): 16 n, +0.001056; large n: 49 n, +0.002040.
* Top gains (DP, before squeeze): n=596 +4.48e-4, 267 +3.71e-4, 53 +3.04e-4,
  845 +2.53e-4, 803 +2.13e-4, 594 +1.46e-4, 178 +1.42e-4, 644 +1.40e-4,
  696 +1.35e-4, 861 +1.27e-4.
  Squeeze improved n=267 to +3.71e-4 total (16.858931 -> 16.851014).
* vs public target (comparison only; 62 improved n have a target row): none
  within 1e-6 (min gap 2.56e-3).
* All winning chains use seam modes 0 and Y only.
* **Diminishing returns**: round 2 combined gain over merged_round1 was
  0.035750; round 3 raw DP gain over merged_round2b is 0.003096 (0.003377 with
  squeeze).  Per lead's guidance this is the last round.

## Files

| file | content |
| --- | --- |
| `report.json` | per-n records for 999 n scanned (L0, excess0, f_best, L, gain, modes, gadget ids, attempts, target), summary + squeeze summary + `squeeze_best` |
| `n{n:04d}.npy` | 65 certified DP candidates |
| `squeezed/n{n:04d}.npy` | 35 squeezed candidates (strictly smaller than the DP candidate) |
| `report_squeeze.json` | squeeze records |
| `gadgets.npz`, `gadgets_key.npz`, `dp.npz`, `donor_pool.npz` | extraction / DP artifacts |
| `extract_dp.log`, `compose.log`, `squeeze.log` | run logs |

## Reproduce (from `competitions/squares-in-squares`)

```bash
BASE=research/frontier/round2b/merged_round2b.csv
OUT=research/frontier/candidates/fault3
THR9=0,0.15,0.3,0.45,0.6,0.75,0.9,0.95,1.0
../../.venv/bin/python -u -m research.frontier.fault_dp --baseline $BASE \
  --extra-donor-dir research/frontier/candidates --out $OUT --nmin 2 --nmax 1000 \
  --wmax 31 --dmax 80 --fmax 0.99 --thr $THR9 --stages extract,dp
../../.venv/bin/python -u -m research.frontier.fault_dp --baseline $BASE \
  --extra-donor-dir research/frontier/candidates --out $OUT --nmin 2 --nmax 1000 \
  --wmax 31 --dmax 80 --fmax 0.99 --thr $THR9 --stages compose --reuse-gadgets --workers 5
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ../../.venv/bin/python -u \
  -m research.frontier.fault_dp_squeeze --out $OUT --workers 5
```
