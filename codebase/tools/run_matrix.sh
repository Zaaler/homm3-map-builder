# usage: run_matrix.sh <outdir> <seed...>   (12 configs: S..XL, +-ug, ffa + allied)
out=$1; shift
cd /c/Users/ZackA/OneDrive/Documents/GitHub/homm3-map-builder/codebase
mkdir -p $out
for seed in "$@"; do
for cfg in "36 2" "36 3 --underground" "72 4" "72 8 --allies 2:6" "72 6 --underground --allies 2:1,1,1,1" "108 6" "108 8 --underground --allies 2:3,2,1" "108 4 --underground" "144 8 --allies 2:1,1,1,1,1,1" "144 6 --underground" "144 4" "72 2 --underground"; do
  set -- $cfg; sz=$1; p=$2; shift 2
  if [[ "$*" == *allies* ]]; then pa=""; else pa="--players $p"; fi
  name=m_${sz}_${p}_$(echo "$*" | tr -dc 'a-z0-9')_s$seed
  r=$(python -m mapgen generate --size $sz $pa "$@" --seed $seed --out $out/$name.h3m 2>&1 | grep -o 'warning.\{0,160\}\|error.*\|Error.*\|"attempt": [0-9]*' | tr '\n' ' ')
  echo "$name :: $r"
done; done
echo GENDONE
python -m mapgen.validate $out --generated | head -1
python -m mapgen.metrics $out --check | grep -c " OK"
python -m mapgen.metrics $out --check | grep FAIL | sed -E 's/ P[0-9].*FAIL/ FAIL/' | cut -c1-200
python -m mapgen.metrics $out/*allies*.h3m --check --teams | grep -c " OK"
python tools/design_gap.py $out --check --classify --json $out/gap.json | tail -3
python -c "
import json,collections; r=json.load(open('$out/gap.json'))
print({n:len(v['out_of_band']) for n,v in r.items() if not n.startswith('_')}); print(collections.Counter(k for n,v in r.items() if not n.startswith('_') for k in v['out_of_band']).most_common())"
echo ALLDONE
