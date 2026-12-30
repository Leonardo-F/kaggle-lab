# v21.6 triwalk optimizer (research)

This directory tracks the Apache-2.0 v21.6 CPU value-set annealer from the
public dataset in [NOTICE.md](NOTICE.md). It is used as a **new optimizer**
on our own existing CSVs (H / merged candidates); no public frontier program
is used as input. It is not part of the production `src/` solver.

## Build (macOS without OpenMP)

```sh
cd competitions/santa-2026
python research/v21/build.py
```

The build writes `experiments/v21-tools/v21_triwalk_pro` and
`libreg_compiler.so`. On this macOS machine `-fopenmp` is unavailable, so the
binary runs single-threaded (`--threads 1`); throughput comes from running
independent id shards in parallel. Linux can add `-fopenmp` to build.py flags.

## Run a verified optimizer pass

```sh
python research/v21/run.py data/puzzles.csv \
  <input.csv> experiments/v21-pass1.csv \
  --time 10 --seed 20261220 --shards 8 --jobs 8
python src/verify.py data/puzzles.csv experiments/v21-pass1.csv
node research/joint-search/replay.cjs data/puzzles.csv experiments/v21-pass1.csv
```

The driver launches one single-threaded v21 process per id shard, merges its
output with the input by per-puzzle shortest program, and checks every row
against the input before writing. `run.py` never reads a public frontier CSV.
For input programs that are only valid for a puzzle subset (e.g. draft
cohorts), use a matching puzzles CSV; for the official data use `data/puzzles.csv`.

Early probe (12 random H puzzles, `--time 10 --multi-temp`, no variants):
3 improvements / 12, total 1193 → 1189 (−4), all 12 replayed legal by
`src/verify.py` after writing. This is a probe, not the full result.
