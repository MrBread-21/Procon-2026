#!/bin/bash
# hexudon_next.exe (sửa 1 gốc) trên 5 map, 22 s/ngày, 7 luồng, không portfolio; seed 1 so final22, seed 2 so base22_s2.
cd /f/Research/Procon2026/BTL_TTUD
K=experiments/mapbench/results/final22.json
BEAM="--auto 1 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2"
for sd in 1 2; do
  for m in real_m28_q1 gen_shortpair_1 gen_shortpair_0 gen_lowfuel_1 gen_p28_1; do
    echo "== $m next seed $sd $(date +%T)"
    python -X utf8 experiments/mapbench/run_day_bench.py --map-dir experiments/mapbench/maps --maps "$m.json" --kinds-from $K --budget 22 --threads 7 --bin cpp/hexudon_next.exe --flags "$BEAM --seed $sd" --tag next22_s${sd}_$m 2>&1 | tail -1
    grep -h "single+" experiments/mapbench/work/next22_s${sd}_$m/$m/cpp_*.log | sed 's/fuel:.*//'
  done
done
echo "== xong $(date +%T)"
