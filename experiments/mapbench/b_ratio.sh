#!/usr/bin/env bash
# Lợi ích 2 máy khi máy B có R lần sức tính của máy A (R seed B × T luồng, chạy lần lượt sau A mỗi ngày).
# Khi thi: A 7 luồng × 26 s, B 3 seed × 5 luồng × ~22 s -> R ≈ 1,8. hard_d.sh dùng R = 3 (B 3 × 4 so với A 4).
# So với hd_1m_s<seed> (A một mình, T luồng), dùng lại đúng khung cặp ngày của lượt đó.
#   bash experiments/mapbench/b_ratio.sh <seed> [T luồng = luồng của hd_1m_s<seed>] [R seed B]
set -u
PY=${PY:-python}
cd "$(dirname "$0")/../.."
S=${1:-1}; T=${2:-4}; RUNS=${3:-2}
R=experiments/mapbench/results
[ -d experiments/mapbench/work/hd_1m_s$S ] || { echo "thiếu work/hd_1m_s$S (chạy hard_d.sh $S trước)"; exit 1; }
FLAGS="--auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --seed $S"
$PY -X utf8 experiments/mapbench/run_day_bench.py --map-dir experiments/mapbench/maps_hard6 --maps "*.json" --budget 23 \
    --threads $T --kinds-from $R/kinds_hard6.json --pair-from "experiments/mapbench/work/hd_1m_s$S/{map}" \
    --peer-seed $((S + 1)) --peer-runs $RUNS --peer-threads $T --flags "$FLAGS" --tag hb_${RUNS}x${T}_s$S \
    > $R/hb_${RUNS}x${T}_s$S.txt 2>&1
echo "xong b_ratio seed $S $(date +%H:%M)"
