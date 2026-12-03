"""Generate many maps and run every gate on them (S9-S12 harness).

    python tools/batch_check.py --seeds 1-20 --size 72 --players 2 [--underground]
        [--factions cove,factory] [--from <maps>] [--load] [--out-dir ../output/batch]

Gates: mapgen.validate (--generated), mapgen.metrics --check thresholds, and with --load
the VCMI editor load check (tools/vcmi_load.py). Prints one line per seed and a summary;
writes summary.json in the output folder. Exit 0 when every map passes every gate run.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m import read_map  # noqa: E402
from mapgen.generate import settings_from, generate, write_map, GenError  # noqa: E402
from mapgen.validate import validate  # noqa: E402
from mapgen.metrics import measure, check  # noqa: E402


def seeds(spec):
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += range(int(a), int(b) + 1)
        else:
            out.append(int(part))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-20")
    ap.add_argument("--size", type=int)
    ap.add_argument("--players", type=int)
    ap.add_argument("--underground", action="store_true", default=None)
    ap.add_argument("--factions")
    ap.add_argument("--from", dest="src", nargs="*")
    ap.add_argument("--load", action="store_true")
    ap.add_argument("--out-dir", default="../output/batch")
    a = ap.parse_args(argv)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    profile = {}
    if a.src:
        from mapgen.profile import build_profile, expand
        profile = build_profile(expand(a.src))
    rows, ok_all = [], True
    for s in seeds(a.seeds):
        t0 = time.time()
        row = {"seed": s}
        try:
            st = settings_from(profile, a.size, a.players, a.underground, s,
                               a.factions.split(",") if a.factions else None)
            name = f"g{st.size}_{st.players}p{'_u' if st.underground else ''}{'_from' if a.src else ''}_s{s}.h3m"
            row["map"] = name
            m, pack, info = generate(st)
            write_map(m, out / name)
            row.update(info)
            m2 = read_map(out / name)
            v = validate(m2, generated=True)
            row["validate"] = v["fail"] or "PASS"
            met = measure(m2)
            bad = check(met)
            row["balance"] = bad or "PASS"
            row["fair"] = {k: round(x, 2) for k, x in met["fairness"].items() if x is not None}
            if a.load:
                from vcmi_load import run
                verdict, _ = run((out / name).resolve(), 240)
                row["load"] = "PASS" if verdict["loaded"] else verdict["errors"][:3] or "no load marker"
        except GenError as e:
            row["error"] = f"GenError: {e}"
        except Exception as e:  # noqa: BLE001
            import traceback
            row["error"] = traceback.format_exc(limit=3)
        row["seconds"] = round(time.time() - t0, 1)
        passed = "error" not in row and row.get("validate") == "PASS" and row.get("balance") == "PASS" \
            and row.get("load", "PASS") == "PASS"
        row["pass"] = passed
        ok_all &= passed
        rows.append(row)
        print(f"seed {s:3d} {'PASS' if passed else 'FAIL'} {row.get('factions', '')} "
              f"val={row.get('validate')} bal={row.get('balance')} load={row.get('load', '-')} "
              f"{row.get('error', '')} {row['seconds']}s", flush=True)
    n = sum(r["pass"] for r in rows)
    print(f"{n}/{len(rows)} maps pass all gates")
    (out / "summary.json").write_text(json.dumps(rows, indent=1, default=str))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(__file__))
    sys.exit(main())
