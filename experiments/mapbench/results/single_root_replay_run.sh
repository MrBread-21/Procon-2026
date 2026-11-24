#!/bin/bash
# Tái hiện các ngày "root 0/1" (mọi gốc trùng, trước đây dừng ở ~14 s/22) từ state thật: hexudon.exe vs hexudon_next.exe.
# Cùng đầu vào (problem, cache, state, khung nếu có), không warm, 22 s, 7 luồng, seed 1. In score + dòng tổng kết ngày.
cd /f/Research/Procon2026/BTL_TTUD
W=experiments/mapbench/work
OUT=results/cpp_solver/single_root
FLAGS="--auto 1 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --seed 1"
for job in "frame22_s1_gen_shortpair_0/gen_shortpair_0 08" "pf22_s1_real_m28_q1/real_m28_q1 07" "final22/gen_p28_1 04" \
           "final22/real_m28_q4 06" "final22/real_m28_q5 09" "pf22_s2_gen_p28_1/gen_p28_1 03"; do
  set -- $job
  src=$W/$1; day=$2; tag=$(basename $1)_$day
  for exe in hexudon hexudon_next; do
    d=$OUT/work/${tag}_$exe; rm -rf $d; mkdir -p $d
    cp $src/problem.txt $src/cache.bin $src/state_$day.txt $d/
    pairs=$(ls $src/pair_*.txt 2>/dev/null | grep -v '\.log' | tr '\n' ',' | sed 's/,$//')
    extra=""; [ -n "$pairs" ] && extra="--pair-wait $pairs"
    cpp/$exe.exe day $d/problem.txt $d/state_$day.txt $d/out.txt --budget-ms 22000 --threads 7 --cache $d/cache.bin $FLAGS $extra > $d/log.txt 2>&1
    echo "$tag $exe: $(grep '^score' $d/out.txt) | $(grep -o '\[[0-9.]*s/22s\].*root [0-9]*/[0-9]*[^f]*' $d/log.txt)"
  done
done
echo "== xong $(date +%T)"
