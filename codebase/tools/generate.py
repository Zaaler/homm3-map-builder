"""Generate whole maps with the learned pipeline (layout model + object model + factions + repair + writer).

    python tools/generate.py --out DIR [--n 20] [--sizes 36,72,108,144] [--underground-share 0.5]
        [--factions random|none|9,10,11] [--seed 0] [--guidance 1.0] [--no-load] [--layout-ckpt P] [--object-ckpt P]

Map i gets size sizes[i % len(sizes)], an underground level with probability --underground-share,
and a player count drawn from the sizes' usual range (36: 2-4, 72: 2-6, 108 and 144: 2-8). With
--factions random (default), each player's town gets a uniformly drawn faction from all 12, Cove,
Factory and Bulwark included. Sampling uses the pipeline defaults (layout 256 steps, temperature
0.8/1.0/1.0; objects 48 steps; guidance 1.0). Models default to mapgen/data/default_models.json.

Writes DIR/<name>.h3m (gzip, as the game stores maps), DIR/<name>.log.json (repair log and checks
before and after repair) and DIR/summary.json: share of maps valid before and after repair (all
checks C1-C10 ok), the failing checks, object counts, and load-check levels (L1 strict re-parse,
L2 VCMI headless; see tools/load_check.py). This is the Phase 2 gate measure (>= 50% valid after repair).
"""
import argparse
import gzip
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from h3m import encode  # noqa: E402
from prefgen import all_ok, default_ckpts  # noqa: E402

PLAYERS = {36: (2, 4), 72: (2, 6), 108: (2, 8), 144: (2, 8)}


def failing(rep):
    return sorted(k for k, v in rep.items() if isinstance(v, dict) and not v.get("ok", True))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--sizes", default="36,72,108,144")
    ap.add_argument("--underground-share", type=float, default=0.5)
    ap.add_argument("--factions", default="random")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--prefix", default="gen")
    ap.add_argument("--no-load", action="store_true")
    ap.add_argument("--layout-ckpt")
    ap.add_argument("--object-ckpt")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--guidance", type=float, default=1.0, help="classifier-free guidance for the classic label (layout and objects)")
    a = ap.parse_args()
    from mapgen.pipeline import Generator
    lc, oc = default_ckpts()
    g = Generator(a.layout_ckpt or lc, a.object_ckpt or oc, device=a.device)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sizes = [int(s) for s in a.sizes.split(",")]
    rng = random.Random(a.seed)
    rows = []
    for i in range(a.n):
        S = sizes[i % len(sizes)]
        ug = rng.random() < a.underground_share
        lo, hi = PLAYERS.get(S, (2, 8))
        players = rng.randint(lo, hi)
        if a.factions == "random":
            factions = [rng.randrange(12) for _ in range(players)]
        elif a.factions == "none":
            factions = None
        else:
            factions = [int(f) for f in a.factions.split(",")]
        seed = a.seed * 1000 + i
        name = f"{a.prefix}_{S}{'u' if ug else ''}_{i:02d}"
        t0 = time.time()
        res = g.generate(size=S, underground=ug, players=players, source=1, factions=factions, seed=seed,
                         guidance=a.guidance, obj_guidance=a.guidance,
                         name=f"Generated {S} #{i}")
        p = out / f"{name}.h3m"
        p.write_bytes(gzip.compress(encode(res["map"]), compresslevel=9))
        row = {"map": p.name, "size": S, "underground": ug, "players": players, "factions": factions, "seed": seed,
               "objects": len(res["spec"].items), "extrapolated": res["extrapolated"],
               "valid_before_repair": all_ok(res["check_before"]), "valid": all_ok(res["check"]),
               "failing_before": failing(res["check_before"]), "failing": failing(res["check"]),
               "seconds": round(time.time() - t0, 1)}
        info = dict(row, check_before=res["check_before"], check=res["check"], log=res["log"],
                    layout_ckpt=a.layout_ckpt or lc, object_ckpt=a.object_ckpt or oc)
        (out / f"{name}.log.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
        rows.append(row)
        print(json.dumps(row), flush=True)
    load = {}
    if not a.no_load:
        from load_check import check as load_check
        lc_res = load_check([str(out / r["map"]) for r in rows], jobs=4, vcmi=True)
        for r in rows:
            v = lc_res.get(str((out / r["map"]).resolve()), {})
            r["load_level"] = v.get("level")
            r["load_error"] = (v.get("L1_error") or v.get("L2_error") or "")[:120] or None
        load = {"L1": sum(1 for r in rows if (r.get("load_level") or 0) >= 1),
                "L2": sum(1 for r in rows if (r.get("load_level") or 0) >= 2)}
    n = len(rows)
    summary = {
        "note": "pretraining used VCMI random maps", "n": n,
        "valid_before_repair": round(sum(r["valid_before_repair"] for r in rows) / n, 3),
        "valid_after_repair": round(sum(r["valid"] for r in rows) / n, 3),
        "failing_after_repair": dict(Counter(k for r in rows for k in r["failing"])),
        "failing_before_repair": dict(Counter(k for r in rows for k in r["failing_before"])),
        "objects_mean": round(sum(r["objects"] for r in rows) / n, 1),
        "load": load, "smoke_test": "unknown (VCMI headless test-map mode crashes, H19)",
        "guidance": a.guidance, "layout_ckpt": a.layout_ckpt or lc, "object_ckpt": a.object_ckpt or oc, "maps": rows}
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "maps"}, indent=1))


if __name__ == "__main__":
    main()
