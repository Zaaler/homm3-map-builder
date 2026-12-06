#!/usr/bin/env bash
# Experiments 1 and 2 (layout layers only, the task's allowance when compute is tight), 3 seeds each.
#
#   bash tools/run_experiments.sh e2|e1 [D]
#
# E2: classic-map count. Full fine-tune of the main pretrain (p1_main_pre/best.pt) on the nested
#     subsets splits/experiments/e2_classic_{90,180,270}.txt, the default fine-tune recipe
#     (lr 5e-5, 80% classic, early stop 8 on classic val) capped at 0.75 h, seeds 0-2.
# E1: random-map count. The 30M DiT (d 384) pretrained 0.75 h from scratch on each tier
#     splits/experiments/e1_random_{2k,5k,10k,20k,all}.txt (cosine to 10%, best on random val),
#     then the same full fine-tune (all 270 classic train maps) capped at 0.5 h, seeds 0-2.
# Each finished run is scored with tools/loss_eval.py (classic val, 16 points, bits per tile) into
# <D>/eval/e1|e2/<run>.json. Finished runs are skipped, so the script can be restarted.
set -u
E=$1
D=${2:-C:/Users/ZackA/homm3-data}
R=$D/runs
X=splits/experiments
mkdir -p $D/eval/$E
# a marker file <D>/<E>_elsewhere means this experiment runs on another machine (E1 on the Thor, H29)
[ -f $D/${E}_elsewhere ] && { echo "$E runs on another machine ($D/${E}_elsewhere)"; exit 0; }
score() { [ -f $D/eval/$E/$1.json ] || python tools/loss_eval.py --ckpt $R/$1/best.pt --out $D/eval/$E/$1.json; }
FT="--classic-share 0.8 --lr 5e-5 --warmup 200 --eval-every 500 --early-stop 8 --select classic_val"
if [ "$E" = e2 ]; then
  for s in 0 1 2; do for n in 90 180 270; do
    r=e2_c${n}_s$s
    [ -f $R/$r/best.pt ] && grep -q '"final"' $R/$r/log.jsonl 2>/dev/null || \
      python tools/train_layout.py --run $R/$r --kind dit --init $R/p1_main_pre/best.pt $FT --hours 0.75 \
        --classic-ids $X/e2_classic_$n.txt --seed $s
    score $r
  done; done
elif [ "$E" = e1 ]; then
  for s in 0 1 2; do for t in 2k 5k 10k 20k all; do
    p=e1_r${t}_s$s
    [ -f $R/$p/best.pt ] && grep -q '"final"' $R/$p/log.jsonl 2>/dev/null || \
      python tools/train_layout.py --run $R/$p --kind dit --arch '{"d":384,"heads":6}' --hours 0.75 \
        --random-ids $X/e1_random_$t.txt --cosine 0.1 --select random_val --eval-every 2000 --seed $s
    f=${p}_ft
    [ -f $R/$f/best.pt ] && grep -q '"final"' $R/$f/log.jsonl 2>/dev/null || \
      python tools/train_layout.py --run $R/$f --kind dit --init $R/$p/best.pt $FT --hours 0.5 --seed $s
    score $f
  done; done
fi
