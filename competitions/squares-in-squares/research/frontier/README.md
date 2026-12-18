# Squares in Squares · frontier study (2026-12-19)

Research worktree `research/squares-frontier`, branched from `456b25c`.
Baseline: `submissions/rectangular_core-score-22.793335259.csv` (official v20 local score 22.793335259).

## Goal

Construct a new, self-contained optimization pipeline from our own layouts and
close as much of the gap to the public frontier (22.02–22.07) as possible,
without importing any other team's coordinates.

Public notebooks and tools were read for *methods* only:

- `inversion/squares-in-squares-per-puzzle-leaderboard` — per-puzzle side
  reference snapshot (498 rows, latest row 2026-12-16), used only to rank
  targets and measure gaps.
- `goodpjw2008/squares-in-squares-hopper-records-lb-22-06670` — delete-one
  screening + force-guided hopper + contact polish.
- `alessandrodaldossi/a-few-hints-from-1000-square-packings` — block/diamond
  analytic scans, fault-line gadget DP, SLP polish, LNS/quench toolbox.
- `tools.zip` from the same team — `fault_dp2.py`, `block_scan.py`,
  `diamond_scan2.py`, `slp.py`, `lns.py`, `quench.py`, `squeeze2.py`,
  `bh.py`, `fill_holes.py`, etc. (ideas re-implemented; no data imported).

## Layout of this directory

| File | Role |
| --- | --- |
| `core.py` | geometry, CSV load/write, fast triage, official v20 one-puzzle certification, candidate archive |
| `squeeze.py` | numba penalty energy + L-BFGS quench; adaptive fixed-side squeeze; finalize |
| `slp.py` | sequential LP contact polish (to be added) |
| `lns.py` | large-neighbourhood perturbation + basin hopping (to be added) |
| `block_scan.py` | analytic general-angle tilted-block-in-grid scan (to be added) |
| `fault_dp.py` | fault-line gadget DP over our own donor packings (to be added) |
| `campaign.py` | target selection, candidate merge, score report, certification |

Run everything with the worktree virtualenv:

```bash
cd competitions/squares-in-squares
../../.venv/bin/python -m research.frontier.<module> ...
```

`core.load_submission(path)` returns `{n: (n,3) float64 array}`;
`core.certify_arrays(x, y, t)` returns `(ok, L, reason)` using the unchanged
official v20 metric on the exact `repr(float)` text; `core.side(x, y, t)` is
the enclosing side.  Candidates should be saved as `.npy` with shape `(n, 3)`.
