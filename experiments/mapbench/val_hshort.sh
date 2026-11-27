#!/usr/bin/env bash
# --hshort (hexudon_r): ngày trước ngày ngắn lập cùng ngày mai. Cả trận 8 map Mock (real_old_M_*), 6 s/ngày như khi thi,
# cùng exe, xen kẽ base/ứng viên theo seed để máy bận như nhau. Map không có ngày < frac × trung bình (Q04 ở 0,6) giống
# hệt base theo thiết kế: chỉ là nhiễu.
#   bash experiments/mapbench/val_hshort.sh "<seeds>" [luồng] [arm:cờ ...]
#   vd. bash experiments/mapbench/val_hshort.sh "1 3 5 7" 7 "base:" "hs3:--hshort 3 --hshort-frac 0.6"
# BENCHX="--short-budget 12": cờ thêm cho run_day_bench (vd. ngày trước ngày ngắn 12 s).
# Kết quả: results/val_hs_<arm>_s<seed>_M.json
set -u
PY=${PY:-python}
cd "$(dirname "$0")/../.."
SEEDS=${1:-"1 3 5 7"}; T=${2:-7}; shift 2 || true
ARMS=("$@"); [ ${#ARMS[@]} -gt 0 ] || ARMS=("base:" "hs3:--hshort 3 --hshort-frac 0.6")
BIN=${BIN:-cpp/hexudon_r8.exe}
F="--auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2"
for S in $SEEDS; do
    for arm in "${ARMS[@]}"; do
        tag=${arm%%:*}; extra=${arm#*:}
        $PY -X utf8 experiments/mapbench/run_day_bench.py --bin $BIN --budget 6 --threads $T \
            --kinds-from experiments/mapbench/results/final22.json --maps "real_old_M_*.json" \
            --tag val_hs_${tag}_s${S}_M --flags "$F --seed $S $extra" ${BENCHX:-} > /dev/null 2>&1
        $PY -X utf8 -c "
import json, sys
r = json.load(open('experiments/mapbench/results/val_hs_${tag}_s${S}_M.json', encoding='utf-8'))
print('$tag s$S', sum(x['score'][1] for x in r), sum(x['score'][2] for x in r), ' '.join('%s:%d' % (x['map'][-3:], x['score'][2]) for x in r), flush=True)"
    done
done
echo "xong val_hshort $(date +%H:%M)"
