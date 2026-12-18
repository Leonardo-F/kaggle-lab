# Reference data (used for target ranking / gap measurement only)

- `per-puzzle-best-2026-12-16.json` — 498 rows (n, L_full, team, date) parsed from
  the rendered table of `inversion/squares-in-squares-per-puzzle-leaderboard`
  (the last row is dated 2026-12-16).  It contains side lengths and owner names,
  **no coordinates**.  Used only to rank targets and measure gaps; never read by
  any generator or merger (see `analysis.py`).
- `small_targets_2026-12-19.json` — `[[n, target_L], ...]` for n<=324 where
  either the 2026-11-24 exact-form target list or the 2026-12-16 snapshot is
  below our round-1 side.  Comparison only.

No public layout data, coordinates or submission files were imported into any
candidate or into the final submission.
