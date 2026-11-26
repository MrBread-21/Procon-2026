#!/usr/bin/env bash
# Cùng 4 luồng: 1 seed × 4 luồng (hd_1m_s<seed>, đã có) vs 2 seed × 2 luồng chọn bài tốt hơn (ts_2x2_s<seed>),
# trên 6 map khó, dùng lại đúng khung cặp ngày của hd_1m_s<seed> để chỉ khác cách chia luồng.
#   bash experiments/mapbench/threads_seeds.sh <seed> [luồng mỗi seed]
set -u
PY=${PY:-python}
cd "$(dirname "$0")/../.."
S=${1:-1}; T=${2:-2}
R=experiments/mapbench/results
[ -d experiments/mapbench/work/hd_1m_s$S ] || { echo "thiếu work/hd_1m_s$S (chạy hard_d.sh $S trước)"; exit 1; }
FLAGS="--auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --seed $S"
$PY -X utf8 experiments/mapbench/run_day_bench.py --map-dir experiments/mapbench/maps_hard6 --maps "*.json" --budget 23 \
    --threads $T --kinds-from $R/kinds_hard6.json --pair-from "experiments/mapbench/work/hd_1m_s$S/{map}" \
    --peer-seed $((S + 1)) --peer-runs 1 --peer-threads $T --flags "$FLAGS" --tag ts_2x${T}_s$S > $R/ts_2x${T}_s$S.txt 2>&1
echo "xong ts seed $S $(date +%H:%M)"
