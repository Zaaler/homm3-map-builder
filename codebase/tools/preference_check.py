"""S11 check: do generated maps move toward the maps they were generated from?

    python tools/preference_check.py <selA.txt|folder> <selB.txt|folder> [--seeds 1-3] [--out-dir ...]

For each selection: build its profile, generate maps from it, measure the generated maps with
the same feature extractor, and report the distance of each generated set to BOTH selections
and to a baseline generated with no preferences. A selection "wins" when its own generated
maps are closer to it than the other selection's maps and the no-preference baseline.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m import read_map, write_map  # noqa: E402
from mapgen.profile import build_profile, expand, map_features  # noqa: E402
from mapgen.generate import generate, settings_from  # noqa: E402


def l1(a, b):
    keys = set(a) | set(b)
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in keys)


def distance(p, q):
    """Weighted feature distance between two profiles (0 = identical)."""
    return {
        "water": abs(p.get("water_share", 0) - q.get("water_share", 0)),
        "underground": abs(p.get("underground", 0) - q.get("underground", 0)),
        "size": abs(p["size"] - q["size"]) / 216,
        "terrain": l1(p["terrain_mix"], q["terrain_mix"]) / 2,
        "factions": l1(p["factions"], q["factions"]) / 2,
        "obstacles": abs(p.get("obstacle_share", 0) - q.get("obstacle_share", 0)),
    }


def gen_set(profile, seeds, out_dir, tag):
    files = []
    for s in seeds:
        st = settings_from(profile, seed=s)
        m, pack, info = generate(st)
        f = out_dir / f"{tag}_s{s}.h3m"
        write_map(m, f)
        files.append(f)
        print(f"  {tag} seed {s}: size {st.size} players {st.players} underground {st.underground} "
              f"water {st.water if st.water is not None else round(profile.get('water_share', 0), 2)} "
              f"factions {info['factions']} attempt {info['attempt']}", flush=True)
    return build_profile(files)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--seeds", default="1-3")
    ap.add_argument("--out-dir", default="../output/s11/pref")
    x = ap.parse_args(argv)
    lo, hi = (int(v) for v in x.seeds.split("-"))
    seeds = range(lo, hi + 1)
    out = Path(x.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sel = {"A": build_profile(expand([x.a])), "B": build_profile(expand([x.b]))}
    gen = {}
    for k in ("A", "B"):
        print(f"selection {k}: {sel[k]['sources']}")
        gen[k] = gen_set(sel[k], seeds, out, k)
    print("baseline (no preferences)")
    gen["0"] = gen_set({}, seeds, out, "base")
    report = {"selection": sel, "generated": gen, "distances": {}}
    ok = True
    for k, other in (("A", "B"), ("B", "A")):
        d_own = distance(gen[k], sel[k])
        d_other = distance(gen[other], sel[k])
        d_base = distance(gen["0"], sel[k])
        report["distances"][k] = {"own": d_own, "other": d_other, "baseline": d_base}
        t_own, t_other, t_base = (sum(d.values()) for d in (d_own, d_other, d_base))
        win = t_own < t_other and t_own < t_base
        ok &= win
        print(f"\nselection {k}: total distance own {t_own:.2f}  other-selection maps {t_other:.2f}  "
              f"baseline {t_base:.2f}  -> {'MOVES TOWARD' if win else 'NO'}")
        for f in d_own:
            print(f"   {f:11s} own {d_own[f]:.3f}  other {d_other[f]:.3f}  baseline {d_base[f]:.3f}")
    (out / "report.json").write_text(json.dumps(report, indent=1, default=str))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
