#!/bin/bash
# So biến thể cờ dễ trên 17 map real_old (Mock + Practice), 6 s/ngày, 3 luồng, một lượt; chạy 2 biến thể song song.
# dùng: sweep.sh <exe> <tag1> "<cờ thêm 1>" <tag2> "<cờ thêm 2>"
cd /f/Research/Procon2026/BTL_TTUD
K=experiments/mapbench/results/final22.json
B=$1
BASE="--rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --horizon 1"
run() { python -X utf8 experiments/mapbench/run_day_bench.py --bin $B --budget 6 --threads ${THREADS:-3} --kinds-from $K --maps "real_old_*.json" \
  --tag $1 --flags "$2 $BASE" > results/cpp_solver/fast6/$1.txt 2>&1; }
run $2 "$3" &
run $4 "$5" &
wait
echo done
