#!/usr/bin/env bash
# Đo lại một lượt theo ngày bằng bản thi: 1 máy (A 7 luồng) vs 2 máy (A 7 luồng + B 3 seed × 5 luồng),
# Mock 8 câu (6 s/ngày) và Practice 5 câu (đề dễ 6 s, đề khó 23 s + khung cặp ngày 240 s như --single-machine).
# Cùng đội hình cho hai cấu hình. bash experiments/mapbench/final_rerun.sh <tag>
set -u
cd "$(dirname "$0")/../.."
T=${1:-fin}
B="python -X utf8 experiments/mapbench/run_day_bench.py --threads 7"
R=experiments/mapbench/results
TWO="--peer-seed 2 --peer-runs 3 --peer-threads 5"
[ -f $R/kinds_prac.json ] || python -X utf8 experiments/mapbench/kinds_once.py --maps "real_m28_q*" --out $R/kinds_prac.json
$B --budget 6 --kinds-from $R/val_r0b_M.json --maps "real_old_M_*" --tag ${T}_M_1m
$B --budget 6 --kinds-from $R/val_r0b_M.json --maps "real_old_M_*" $TWO --tag ${T}_M_2m
$B --budget 6 --kinds-from $R/kinds_prac.json --maps "real_m28_q[25].json" --tag ${T}_P_easy_1m
$B --budget 6 --kinds-from $R/kinds_prac.json --maps "real_m28_q[25].json" $TWO --tag ${T}_P_easy_2m
$B --budget 23 --kinds-from $R/kinds_prac.json --maps "real_m28_q[134].json" --pair-seconds 240 --pair-full --tag ${T}_P_hard_1m
$B --budget 23 --kinds-from $R/kinds_prac.json --maps "real_m28_q[134].json" --pair-seconds 240 --pair-full $TWO --tag ${T}_P_hard_2m
echo "XONG"
