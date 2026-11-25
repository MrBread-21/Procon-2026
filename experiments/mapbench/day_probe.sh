#!/bin/bash
# Chạy lại một số ngày của một lượt đã chơi từ đúng state_XX.txt, nhiều seed, in suất ngày.
# usage: RUN=<thư mục lượt> OUT=<thư mục tạm> day_probe.sh BIN "flags thêm" ["seeds"] ["ngày"] [budget_ms]
# Biến môi trường: ROOT_DEBUG=1 in suất/xăng từng gốc, OPSEED_DEBUG=1 in kế hoạch opseed (hexudon_r).
# usage: d78.sh BIN "extra flags" [seeds] [days] [budget]
cd /f/Research/Procon2026/BTL_TTUD
RUN=${RUN:-experiments/mapbench/work/val_r0b_M/real_old_M_Q03}
W=${OUT:-experiments/mapbench/work/day_probe}; mkdir -p $W
BIN=$1; EX=$2; SEEDS=${3:-"1 2 3"}; DAYS=${4:-"07 08"}; B=${5:-6000}
for d in $DAYS; do
  line="day $d [$EX]:"
  for s in $SEEDS; do
    tag=$(echo "$BIN$EX$s$d" | md5sum | cut -c1-8)
    [ -f $RUN/cache.bin ] && { cp $RUN/cache.bin $W/c_$tag.bin; cp $RUN/cache.bin.mode $W/c_$tag.bin.mode; } || rm -f $W/c_$tag.bin*
    $BIN day $RUN/problem.txt $RUN/state_$d.txt $W/o_$tag.txt --budget-ms $B --threads 4 --cache $W/c_$tag.bin --auto 2 --rbeam 3 --rcands 4 --rdepth 2 --rkeep 2 --seed $s $EX 2>$W/e_$tag.log >/dev/null
    line="$line $(grep -m1 '^score' $W/o_$tag.txt | cut -d' ' -f2,3 | tr ' ' /)"
  done
  echo "$line"
done
