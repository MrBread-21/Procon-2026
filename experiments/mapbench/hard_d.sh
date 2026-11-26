#!/usr/bin/env bash
# D trên 6 map khó (bản thi đang mất D): 1 máy (A) vs 2 máy (A + B 3 seed), cùng đội hình, 23 s/ngày,
# khung cặp ngày theo hạn chót thật (máy B tính khi thi; ở đây tính trước ngày 1 với thời gian như khi thi).
#   bash experiments/mapbench/hard_d.sh <seed A> [luồng A] [luồng mỗi seed B]
# Kết quả: results/hd_1m_s<seed>.json, results/hd_2m_s<seed>.json
set -u
PY=${PY:-python}
cd "$(dirname "$0")/../.."
S=${1:-1}; T=${2:-4}; TB=${3:-4}
R=experiments/mapbench/results
DIR=experiments/mapbench/maps_hard6
[ -f $R/kinds_hard6.json ] || $PY -X utf8 experiments/mapbench/kinds_once.py --map-dir $DIR --maps "*" --out $R/kinds_hard6.json --threads $T
FLAGS="--auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --seed $S"
run() {
    $PY -X utf8 experiments/mapbench/run_day_bench.py --map-dir $DIR --maps "*.json" --budget 23 --threads $T \
        --kinds-from $R/kinds_hard6.json --pair-seconds 240 --flags "$FLAGS" "$@"
}
run --tag hd_1m_s$S > $R/hd_1m_s$S.txt 2>&1
run --peer-seed $((S + 1)) --peer-runs 3 --peer-threads $TB --tag hd_2m_s$S > $R/hd_2m_s$S.txt 2>&1
echo "xong seed $S $(date +%H:%M)"
