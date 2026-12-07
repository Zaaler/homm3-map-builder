"""Pick the delivered maps from candidate folders and write them with their evidence.

    python tools/select_deliverables.py --cand DIR=mode [--cand ...] --threshold T --out output/diffusion [--n 20]

A candidate qualifies when it is valid after repair (all checks C1-C10, from its .log.json) and is not
a near-copy: its shift-tolerant terrain distance to the nearest classic training map
(`evaluate.nearest`) is at or above T, the task's threshold (1st percentile of classic test-to-train
distances, from the final evaluation). Remix / inpaint maps also need their distance to their own
source (sources.json) at or above T. Qualifying maps are taken round-robin over the candidate folders
(modes) and sizes, in a fixed order, preferring maps that add a faction not yet covered, until --n.
Each delivered map gets: the .h3m (gzip, as the game stores maps), its repair log, a sprite preview of
every level (`render_map`, half size), and a row in manifest.json / MANIFEST.md with mode, size,
levels, players, factions, validity before/after repair, nearest training map and distance, load-check
level (L1 strict re-parse, L2 VCMI headless) and the smoke test ("unknown", H19).
"""
import argparse
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from evaluate import load_classic, nearest, agreement, rec_from_h3m  # noqa: E402

FACTIONS = ["Castle", "Rampart", "Tower", "Inferno", "Necropolis", "Dungeon", "Stronghold", "Fortress",
            "Conflux", "Cove", "Factory", "Bulwark"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cand", action="append", required=True)
    ap.add_argument("--threshold", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=20)
    a = ap.parse_args()
    train = load_classic("train")
    pools = []
    for c in a.cand:
        d, _, mode = c.partition("=")
        d = Path(d)
        srcs = json.loads((d / "sources.json").read_text(encoding="utf-8")) if (d / "sources.json").exists() else {}
        rows = []
        for p in sorted(d.glob("*.h3m")):
            log = json.loads(p.with_name(p.stem + ".log.json").read_text(encoding="utf-8"))
            if not log.get("valid"):
                continue
            r = rec_from_h3m(p)
            dist, nn = nearest(r, train)
            if dist is not None and dist < a.threshold:
                continue
            row = {"file": p, "mode": mode, "size": int(log["size"]), "levels": 2 if log.get("underground") else 1,
                   "players": log.get("players"), "factions": log.get("factions") or [],
                   "valid_before_repair": bool(log.get("valid_before_repair")), "valid_after_repair": True,
                   "nn": nn, "nn_distance": dist, "log": log}
            if p.name in srcs:
                s = rec_from_h3m(srcs[p.name])
                sd = 1 - agreement(r["terrain"], s["terrain"]) if s["terrain"].shape == r["terrain"].shape else None
                if sd is not None and sd < a.threshold:
                    continue
                row["source"], row["source_distance"] = Path(srcs[p.name]).name, sd
            rows.append(row)
        print(mode, d.name, "qualifying", len(rows), flush=True)
        pools.append(rows)
    # round-robin over modes; within a mode cycle sizes; prefer new factions
    chosen, seen_f, size_turn = [], set(), defaultdict(int)
    while len(chosen) < a.n and any(pools):
        for rows in pools:
            if not rows or len(chosen) >= a.n:
                continue
            sizes = sorted({r["size"] for r in rows})
            want = sizes[size_turn[id(rows)] % len(sizes)]
            size_turn[id(rows)] += 1
            cands = [r for r in rows if r["size"] == want]
            best = max(cands, key=lambda r: len(set(r["factions"]) - seen_f))
            rows.remove(best)
            chosen.append(best)
            seen_f |= set(best["factions"])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    from load_check import check as load_check
    import subprocess
    lc = load_check([str(r["file"]) for r in chosen], jobs=4, vcmi=True)
    manifest = []
    for i, r in enumerate(chosen):
        name = f"{i + 1:02d}_{r['mode']}_{r['size']}{'u' if r['levels'] == 2 else ''}"
        dst = out / f"{name}.h3m"
        shutil.copyfile(r["file"], dst)
        (out / f"{name}.log.json").write_text(json.dumps(r["log"], indent=1, default=str), encoding="utf-8")
        for z in range(r["levels"]):
            subprocess.run([sys.executable, str(HERE.parent / "render_map.py"), str(dst), "--level", str(z),
                            "--out", str(out / f"{name}.L{z}.png")], check=True, capture_output=True)
            full = out / f"{name}.L{z}.png"
            from PIL import Image
            im = Image.open(full)
            im.thumbnail((1200, 1200))
            im.save(full, optimize=True)
            for extra in out.glob(f"{name}.L{z}*.half.png"):
                extra.unlink()
        v = lc.get(str(Path(r["file"]).resolve()), {})
        manifest.append({"map": dst.name, "mode": r["mode"], "size": r["size"], "levels": r["levels"],
                         "players": r["players"], "factions": [FACTIONS[f] for f in r["factions"]],
                         "valid_before_repair": r["valid_before_repair"], "valid_after_repair": True,
                         "repairs": len([x for x in r["log"].get("log", []) if not x.startswith(("sampled", "factions", "dwellings"))]),
                         "nearest_training_map": r["nn"], "nn_distance": round(r["nn_distance"], 4) if r["nn_distance"] is not None else None,
                         "source": r.get("source"), "source_distance": round(r["source_distance"], 4) if r.get("source_distance") is not None else None,
                         "load_level": v.get("level"), "smoke_test": "unknown (VCMI headless test-map mode crashes, H19)",
                         "candidate": str(r["file"])})
    res = {"note": "pretraining used VCMI random maps", "near_copy_threshold": a.threshold,
           "factions_covered": sorted({f for m in manifest for f in m["factions"]}), "maps": manifest}
    (out / "manifest.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    lines = ["# Delivered maps", "", "Pretraining used VCMI random maps. Generated by the learned pipeline "
             "(layout DiT + object grid model + factions + repair + writer); see `reports/final_summary.md`.", "",
             f"Near-copy threshold (1st percentile of classic test-to-train distance): {a.threshold:.4f}. "
             "Load level: L1 strict re-parse, L2 VCMI headless load. Smoke test: unknown (VCMI 1.7.5's headless "
             "test-map mode crashes, even on an unmodified classic map). The maps have not been opened in HotA "
             "itself (load check L3 was dropped: GUI automation is not permitted, H4).", "",
             "| Map | Mode | Size | Players | Factions | Valid before / after repair | Repairs | Nearest training map (distance) | Load |",
             "|---|---|---|---|---|---|---|---|---|"]
    for m in manifest:
        lv = f"{m['size']}{' + underground' if m['levels'] == 2 else ''}"
        nn = f"{Path(m['nearest_training_map']).stem if m['nearest_training_map'] else '-'} ({m['nn_distance']})"
        lines.append(f"| `{m['map']}` | {m['mode']} | {lv} | {m['players']} | {', '.join(m['factions']) or 'random'} | "
                     f"{'yes' if m['valid_before_repair'] else 'no'} / yes | {m['repairs']} | {nn} | L{m['load_level']} |")
    lines += ["", f"Factions covered: {', '.join(res['factions_covered'])}.", ""]
    (out / "MANIFEST.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "maps"}, indent=1), len(manifest), "maps")


if __name__ == "__main__":
    main()
