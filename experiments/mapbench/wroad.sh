#!/usr/bin/env bash
# --w-road 0.3 (phạt bước đường ngày trước ngày ngắn) vs base trên real_m28_q1 + gen_shortpair_1,
# cấu hình như hard_d.sh: 23 s/ngày, đội hình kinds_hard6.json, khung cặp ngày theo hạn chót thật.
#   bash experiments/mapbench/wroad.sh <seed> [luồng] [seed máy B, 0 = 1 máy]
# Kết quả: results/wr_{base,03}_[2m_]s<seed>_<map>.json
set -u
PY=${PY:-python}
cd "$(dirname "$0")/../.."
S=${1:-9}; T=${2:-3}; PB=${3:-0}
R=experiments/mapbench/results
DIR=experiments/mapbench/maps_hard6
BASE="--auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --seed $S"
PEER=(); M=""
[ "$PB" -gt 0 ] && { PEER=(--peer-seed "$PB" --peer-runs 3 --peer-threads "$T"); M="2m_"; }
for map in real_m28_q1 gen_shortpair_1; do
    for cfg in base 03; do
        FLAGS="$BASE"; [ $cfg = 03 ] && FLAGS="--w-road 0.3 $BASE"
        $PY -X utf8 experiments/mapbench/run_day_bench.py --map-dir $DIR --maps "$map.json" --budget 23 --threads $T \
            --kinds-from $R/kinds_hard6.json --pair-seconds 240 --flags "$FLAGS" "${PEER[@]}" \
            --tag wr_${cfg}_${M}s${S}_$map > $R/wr_${cfg}_${M}s${S}_$map.txt 2>&1
    done
done
echo "xong wroad seed $S $(date +%H:%M)"
