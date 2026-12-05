"""Encode every map into a training record (mapgen.dataset): resumable, parallel.

    python tools/build_dataset.py --classic            # classic train + val -> <D>/ds/classic/
    python tools/build_dataset.py --classic-test       # classic test maps -> <D>/ds/classic_test/ (final evaluation only)
    python tools/build_dataset.py --vcmi [--jobs 12]   # all VCMI maps -> <D>/ds/vcmi/
    python tools/build_dataset.py --hota               # the 4 HotA random maps -> <D>/ds/hota/

Each set gets `<id>.npz` + `manifest.jsonl` (meta of every record, or the error). Existing records
are skipped, so the command is safe to rerun.
"""
import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
ROOT = HERE.parents[2]
GAME = ROOT / "GOG Galaxy" / "Games" / "HoMM 3 Complete"
DATA = Path.home() / "homm3-data"
SPLITS = HERE.parents[1] / "splits"
_V = {}


def split(name):
    return [x for x in (SPLITS / f"{name}.txt").read_text(encoding="utf-8").split("\n") if x]


def _job(args):
    kind, src, dst, rid = args
    from mapgen import dataset as DS
    try:
        if kind == "vmap":
            if "vocab" not in _V:
                from h3m.layers import load_vocab
                _V["vocab"] = load_vocab()
            rec = DS.from_vmap(src, _V["vocab"])
        else:
            from h3m import read_map
            rec = DS.from_h3m(read_map(src), source=kind)
        DS.save(rec, dst)
        return dict(json.loads(str(rec["meta"])), id=rid, ok=True)
    except Exception as e:  # noqa: BLE001 - report every map
        return {"id": rid, "ok": False, "error": f"{type(e).__name__}: {e}"}


def run(name, jobs_list, jobs):
    out = DATA / "ds" / name
    out.mkdir(parents=True, exist_ok=True)
    man = out / "manifest.jsonl"
    done = set()
    if man.exists():
        done = {json.loads(l)["id"] for l in man.read_text(encoding="utf-8").splitlines() if json.loads(l).get("ok")}
    todo = [(k, str(s), str(out / f"{rid}.npz"), rid) for k, s, rid in jobs_list if rid not in done]
    print(f"{name}: {len(todo)} to encode ({len(done)} done)", flush=True)
    t0 = time.time()
    with open(man, "a", encoding="utf-8") as f, Pool(jobs) as pool:
        for i, r in enumerate(pool.imap_unordered(_job, todo, chunksize=8), 1):
            f.write(json.dumps(r) + "\n")
            if i % 2000 == 0:
                f.flush()
                print(f"  [{i}/{len(todo)}] {i / (time.time() - t0) * 60:.0f}/min", flush=True)
    rows = [json.loads(l) for l in man.read_text(encoding="utf-8").splitlines()]
    ok = {r["id"] for r in rows if r.get("ok")}
    print(f"{name}: {len(ok)} ok, {len({r['id'] for r in rows} - ok)} failed ({time.time() - t0:.0f}s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--classic", action="store_true")
    ap.add_argument("--classic-test", action="store_true")
    ap.add_argument("--vcmi", action="store_true")
    ap.add_argument("--hota", action="store_true")
    ap.add_argument("--jobs", type=int, default=12)
    a = ap.parse_args()
    if a.classic:
        run("classic", [("classic", GAME / "Maps" / n, Path(n).stem) for n in split("classic_train") + split("classic_val")], a.jobs)
    if a.classic_test:
        run("classic_test", [("classic", GAME / "Maps" / n, Path(n).stem) for n in split("classic_test")], a.jobs)
    if a.hota:
        run("hota", [("hota", f, "hota_" + f.stem.replace(",", "_").replace(";", "-").replace(" ", "_"))
                     for f in sorted((GAME / "random_maps").glob("*.h3m"))], a.jobs)
    if a.vcmi:
        v = DATA / "rmg_pretrain" / "v1" / "vmap"
        run("vcmi", [("vmap", v / f"{rid}.vmap", rid) for rid in split("random_train") + split("random_holdout")], a.jobs)


if __name__ == "__main__":
    main()
