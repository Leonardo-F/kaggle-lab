# Squares in Squares · frontier study (2026-12-19)

Research worktree `research/squares-frontier`, branched from `456b25c`.
Baseline: `submissions/rectangular_core-score-22.793335259.csv` (official v20 local score 22.793335259).

**Result: 22.793335259 → 22.691862509** (473 improved puzzles, Σ(L₀−L)/√n =
0.101472749, full official v20 certification 1000/1000 on literal and
transport paths).  `submissions/latest.json` and the offline simulator embed
the simulator-compatible release **22.691864805** (998 layouts dilated to a
2e-9 minimum gap, cost 2.3e-6).  Full write-up, all attempted approaches and
reproduction commands: [`docs/frontier-2026-12-19.md`](../../docs/frontier-2026-12-19.md).

Public notebooks/tools were read for *methods* only; no public coordinates or
layouts were imported.  `reference/` holds the 2026-12-16 per-puzzle side
snapshot (498 rows, side lengths only) and the small-n target list, used only
to rank targets and measure gaps.

## Final pipeline modules

| File | Role |
| --- | --- |
| `core.py` | geometry, CSV load/write, fast SAT triage, official v20 one-puzzle certification, candidate archive |
| `squeeze.py` | numba penalty energy + L-BFGS quench; adaptive fixed-side squeeze; finalize |
| `slp.py` | sequential LP contact polish (HiGHS, kink branches, trust region) |
| `lns.py` | cheap-probe LNS: structured band moves + generic cluster/swap moves, basin hopping |
| `fault_dp.py` | fault-line gadget DP over our own donor packings (extract → DP → compose → certify) |
| `fault_dp_squeeze.py` | post-squeeze of DP winners |
| `campaign_squeeze.py` | full-portfolio L-BFGS squeeze, archives certified improvements |
| `campaign_closure.py` | monotone deletion + L-border closure moves |
| `campaign_local_lns.py`, `campaign_local_slp.py` | LNS / SLP batch runners and reports |
| `small_targets.py` | target-side attempts + small/twisted LNS sweeps |
| `campaign_merge.py` | per-n best certified candidate → merged CSV (untouched rows verbatim) |
| `make_simulator_release.py` | dilate to a simulator-compatible release (min gap 2e-9) |
| `analysis.py` | gap diagnostics vs the reference snapshot |

Intermediate archives produced during the round (candidate `.npy`, per-round
`merged_*.csv`, per-run reports, gadget `.npz`, the negative-result block-scan
scripts) were pruned after their numbers were folded into the write-up.  Re-run
any stage through its module docstring; default work directories are
`research/frontier/work/...`.

Run everything from `competitions/squares-in-squares` with the worktree venv:

```bash
../../.venv/bin/python -m research.frontier.<module> ...
```

The numba-based modules need `numba` in addition to the repository
requirements.
