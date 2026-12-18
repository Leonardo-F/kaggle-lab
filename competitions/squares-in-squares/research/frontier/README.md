# Squares in Squares · frontier study (2026-12-19)

Research worktree `research/squares-frontier`, branched from `456b25c`.
Baseline: `submissions/rectangular_core-score-22.793335259.csv` (official v20 local score 22.793335259).

**Result: 22.793335259 → 22.691862509** (473 improved puzzles, Σ(L₀−L)/√n =
0.101472749, full official v20 certification 1000/1000 on both literal and
transport paths).  Simulator-compatible release: 22.691864805.  Full method write-up: `docs/frontier-2026-12-19.md`.

Public notebooks and tools were read for *methods* only; no public coordinates
or layouts were imported.  The 2026-12-16 per-puzzle side snapshot
(`reference/per-puzzle-best-2026-12-16.json`, 498 rows) was used only to rank
targets and measure gaps.

## Rounds

| Round | What | Side total | Delta | Certification |
| --- | --- | ---: | ---: | --- |
| baseline | `submissions/rectangular_core-score-22.793335259.csv` | 22.793335259 | — | v20 full |
| 1 | fault DP THR7 + DP squeeze + LNS + squeeze-all | 22.735798820 | −0.057536438 | v20 full |
| 2 | round1 donors → fault DP THR7/THR9 + squeeze + LNS + closure + small | 22.703631303 | −0.032167517 | v20 full |
| 2b | incremental THR9 / squeeze / LNS / closure | 22.699788945 | −0.003842358 | v20 full |
| 3 | round2b donors → fault DP + LNS3 + small2 + closure | 22.694986899 | −0.004802046 | merge; final re-certified |
| 4 | LNS4 seed 2 + closure3 | 22.692252411 | −0.002734488 | v20 full |
| 5 | LNS4 seed 3 increment | **22.691862509** | −0.000389902 | v20 full |

Round artifacts: `round1/`, `round2/`, `round2b/`, `round3/`, `round4/`,
`round5/` (each has `merged_*.csv`, `merge_report.json`, and for 1,2,2b,4,5
the official `*.certification.json`).  `make_simulator_release.py` derives the
simulator-compatible dilated CSV (`merged_round5_sim.csv`).

## Modules

| File | Role |
| --- | --- |
| `core.py` | geometry, CSV load/write, fast SAT triage, official v20 one-puzzle certification, candidate archive |
| `squeeze.py` | numba penalty energy + L-BFGS quench; adaptive fixed-side squeeze; finalize |
| `slp.py` | sequential LP contact polish (HiGHS, kink branches, trust region) |
| `lns.py` | cheap-probe LNS: structured band moves + generic cluster-swap moves, basin hopping |
| `fault_dp.py` | fault-line gadget DP over our own donor packings (extract → DP → compose → certify) |
| `fault_dp_squeeze.py`, `fault_dp_combine.py` | post-squeeze of DP winners; combine THR variants |
| `block_scan.py`, `block_build.py`, `block_sweep.py`, ... | analytic general-angle tilted-block-in-grid scan (+ refutation probe) |
| `small_targets.py`, `small_report.py` | target-side attempts + small/twisted LNS sweeps |
| `campaign_squeeze.py` | squeeze a full portfolio, archive certified improvements |
| `campaign_local_slp.py`, `campaign_local_lns.py`, `campaign_local_report.py` | SLP/LNS runners and summaries |
| `campaign_closure.py` | monotone deletion + L-border closure moves on a merged portfolio |
| `campaign_merge.py` | per-n best certified candidate → merged CSV (preserves untouched rows verbatim) |
| `analysis.py` | gap diagnostics vs the reference snapshot |

Run everything from `competitions/squares-in-squares` with the worktree venv:

```bash
../../.venv/bin/python -m research.frontier.<module> ...
```

`core.load_submission(path)` returns `{n: (n,3) float64 array}`;
`core.certify_arrays(x, y, t)` returns `(ok, L, reason)` using the unchanged
official v20 metric on the exact `repr(float)` text; `core.side(x, y, t)` is
the enclosing side.  Candidates are `.npy` with shape `(n, 3)`.

## Candidate directories (`candidates/`)

| dir | content |
| --- | --- |
| `fault/`, `fault2/`, `fault3/` | fault-DP rounds 1–3 (npy + report + log; `squeezed/`, `v_thr9/` variants) |
| `local/{slp,lns,lns2,lns3,lns4}/` | SLP and LNS candidates + reports |
| `small/`, `small2/` | small-n `target-side` attempts and LNS sweeps |
| `closure/`, `closure2/`, `closure3/` | closure moves per round |
| `squeeze_all/` | full L-BFGS squeeze of the baseline |
| `block/` | block/diamond scan finalists + screen reports (mostly negative result) |

The 1000-puzzle best at the end of this round is
`round5/merged_round5.csv` → `submissions/rectangular_core-score-22.691862509.csv`.
`submissions/rectangular_core-score-22.691864805.csv` is the
simulator-compatible dilated release (`submissions/latest.json`).
