#!/usr/bin/env bash
# Quick realism dev loop (map-refinement-visual): 6 configs x the given seeds, then the
# realism features, the design gate, balance and the placement features. Run from codebase/
#   bash tools/realism_dev.sh <outdir> <seeds...>
set -u
OUT=$1; shift
mkdir -p "$OUT"
CONFIGS=("36 2" "72 4" "72 2 --underground" "108 8 --allies 2:6" "144 6 --underground" "144 4")
for seed in "$@"; do
  for c in "${CONFIGS[@]}"; do
    set -- $c
    name="$(echo "$c" | tr -d ' :,-' )_s$seed"
    python -m mapgen generate --size $1 --players $2 "${@:3}" --seed "$seed" --out "$OUT/$name.h3m" >/dev/null 2>&1 \
      || echo "generate exit $? : $name"
  done
done
echo "== balance"
python -m mapgen metrics "$OUT"/*.h3m --check 2>&1 | grep -c " OK$" | sed 's/^/balance OK: /'
python -m mapgen metrics "$OUT"/*.h3m --check 2>&1 | grep FAIL
echo "== realism (value, band lo, band hi)"
python tools/design_gap.py "$OUT"/*.h3m 2>&1 | grep -E "^[A-Za-z0-9_]+\.h3m|^  (obst_native|obst_big|obst_variety|obst_range|coast_straight|road_straight|obst_per_100|open_share) "
python tools/design_gap.py "$OUT"/*.h3m --check --classify 2>&1 | tail -3
echo "== placement (learned-terrain: entrance roads, treasure piles, guards; refs = 80 reference maps)"
python tools/placement_check.py "$OUT" --refs 80 2>/dev/null | tail -2
