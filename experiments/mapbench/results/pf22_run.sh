#!/bin/bash
# Portfolio hai máy giả lập trên một máy: 22 s/ngày, A 7 luồng, B 7 luồng (máy thật 16 → số đo thận trọng).
# Đội hình lấy từ final22 (pick) để so cùng đội hình. Mốc: final22 (seed 1, không portfolio) + base seed 2 dưới đây.
cd /f/Research/Procon2026/BTL_TTUD
K=experiments/mapbench/results/final22.json
BEAM="--auto 1 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2"
MAPS="real_m28_q1 gen_shortpair_1 gen_shortpair_0 gen_lowfuel_1 gen_p28_1"
for sd in 1 2; do
  for m in $MAPS; do
    echo "== $m portfolio seed $sd (B seed $((sd+100))) $(date +%T)"
    python -X utf8 experiments/mapbench/run_day_bench.py --map-dir experiments/mapbench/maps --maps "$m.json" --kinds-from $K --budget 22 --threads 7 --flags "$BEAM --seed $sd" --peer-seed $((sd+100)) --tag pf22_s${sd}_$m 2>&1 | tail -1
  done
done
for m in $MAPS; do
  echo "== $m base seed 2 $(date +%T)"
  python -X utf8 experiments/mapbench/run_day_bench.py --map-dir experiments/mapbench/maps --maps "$m.json" --kinds-from $K --budget 22 --threads 7 --flags "$BEAM --seed 2" --tag base22_s2_$m 2>&1 | tail -1
done
echo "== xong $(date +%T)"
