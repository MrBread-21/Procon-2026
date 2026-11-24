#!/bin/bash
# Trần chuỗi ngày ngắn: (1) diagnose_days q1 ngày 7 8 (1-based) từ vị trí thật; (2) pair_study KHÔNG START
# (xe tự chọn vị trí đầu ngày a, đường ngày a thông, không xét xăng) 240 s, 7 luồng. Ngày pair_study 0-based.
cd /f/Research/Procon2026/BTL_TTUD
W=experiments/mapbench/work/final22
echo "== diagnose q1 ngày 7 8 $(date +%T)"
python -X utf8 experiments/mapbench/diagnose_days.py $W/real_m28_q1 7 8 --budget 25 --threads 7
for job in "real_m28_q1 6 7" "gen_shortpair_1 5 6" "gen_shortpair_1 6 7" "gen_shortpair_0 6 7"; do
  set -- $job
  echo "== pair_study $1 ngày $(($2+1)),$(($3+1)) (1-based) P=4 240 s $(date +%T)"
  THREADS=7 cpp/pair_study.exe $W/$1/problem.txt 4 $2 $3 240 1 results/cpp_solver/ceiling/frame_$1_$2_$3.txt | grep -E "pair study|best|saved|thread 0:"
done
echo "== xong $(date +%T)"
