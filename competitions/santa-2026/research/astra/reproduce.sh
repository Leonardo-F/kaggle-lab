#!/usr/bin/env bash
# Orchestrate the existing CLI and the pinned third-party research baselines.
# All CSV and native build artifacts stay outside the tracked source tree.
set -euo pipefail
if [[ $# != 2 && $# != 4 ]]; then
    echo "Usage: bash reproduce.sh puzzles.csv NEW_DIR [HANSEN_CHECKOUT sample_submission.csv]" >&2
    exit 2
fi
root=$(cd "$(dirname "$0")/../.." && pwd)
puzzles=$(realpath "$1")
mkdir "$2"
out=$(realpath "$2")
if [[ $# == 4 ]]; then
    external=$(realpath "$3")
    sample=$(realpath "$4")
    [[ $(git -C "$external" rev-parse HEAD) == 2e607934293cea52e06ef035d7b3d34dfb79d9f4 ]]
    git -C "$external" diff --quiet HEAD --
fi
cd "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
unset SANTA_PROFILE
jobs=${JOBS:-4}
solver="$root/src/graph_solver.py"
base="$root/submissions/v16-r06-history-score-144697.csv"
python "$root/src/verify.py" "$puzzles" "$base"
python "$root/src/algorithms/native/build.py"
optimize() {
    local input=$1 name=$2 strategy=$3 trials=$4 budget=$5 seed=${6:-20261210}
    python "$solver" "$puzzles" --mode optimize --baseline "$input" --jobs "$jobs" \
        --strategy "$strategy" --trials "$trials" --pair-budget "$budget" --seed "$seed" \
        --checkpoint "$name.db" --output "$name.csv" | tee "$name.log"
}
merge() {
    python "$root/src/merge_submissions.py" "$puzzles" "$1.csv" "$2.csv" -o "$3.csv" | tee "$3.log"
}

# No program input on the independent route.
python "$solver" "$puzzles" --version v16 --jobs "$jobs" --output independent.csv \
    --checkpoint independent.db | tee independent.log
# Repository algorithms only. Merge gives ties to the second file.
optimize "$base" bfull exchange 28 1600
optimize "$base" strong exchange 140 1300 111
merge strong bfull trial1
optimize trial1.csv strong2 exchange 185 1100 617
optimize "$base" wfull exchange-wide 64 1300
merge wfull strong2 trial2
optimize trial2.csv beam exchange-beam 108 1550 573011
merge independent beam own0
optimize own0.csv own1 exchange-beam 148 1450 20261212
optimize own1.csv own2 residue 27 14
optimize own2.csv own3 residue-window 55 30
optimize own3.csv own4 exchange-beam 230 1400 77131
optimize own4.csv own5 exchange-pair 108 1250 67111
if [[ $# == 2 ]]; then
    python "$root/research/astra/audit.py" "$puzzles" "$out" --own-only
    exit 0
fi

# Neither public submission CSV nor a program bank enters this experiment.
wang="$external/generative/wang"
g++ -O3 -std=c++20 "$wang/anneal.cpp" -o anneal
g++ -O3 -std=c++20 "$wang/incremental.cpp" -o incremental
g++ -O3 -std=c++17 "$external/solvers/native/virtual.cpp" -o virtual
python -B "$wang/replay_search.py" "$puzzles" "$base" wang.csv --binary-dir . --jobs "$jobs" --rounds 35
(
    cd "$external"
    python -B -m solvers.graphs.virtual_search "$puzzles" "$sample" "$out/fresh.csv" \
        --exe "$out/virtual" --fresh --leaves 86 --width 6 --scan 1 --joins 13 \
        --jobs "$jobs" --raw "$out/raw.csv" --metrics "$out/fresh_metrics.csv"
)
python "$root/src/verify.py" "$puzzles" raw.csv
optimize raw.csv whansen exchange-wide 80 1400
merge whansen independent coldpair
optimize coldpair.csv coldboost exchange-beam 125 1250 193107
optimize coldboost.csv coldres residue 26 12
optimize coldres.csv coldfinal exchange-weave 109 1300 7717
merge whansen own0 ext1
merge wang ext1 frontier0
optimize frontier0.csv frontier1 exchange-wide 165 1600 920457
merge own2 frontier1 frontier2
optimize frontier2.csv frontier3 residue 34 18
optimize frontier3.csv no_weave residue 45 24
optimize frontier3.csv weave residue-weave 45 24
python -B "$wang/replay_search.py" "$puzzles" frontier3.csv wang2.csv --binary-dir . \
    --jobs "$jobs" --mode incremental --rounds 180 --seed-offset 9109
merge own4 wang2 f4
merge weave f4 f5
merge own5 f5 f6
merge coldfinal f6 f7
optimize f7.csv final exchange-weave 159 1300 921773
python "$root/research/astra/audit.py" "$puzzles" "$out"
