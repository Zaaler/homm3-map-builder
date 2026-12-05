"""Build the random-map pretraining set: VCMI RMG maps -> stacked categorical layers (.npz).

    python tools/build_rmg_dataset.py --build-vocab                 # once: mapgen/data/object_vocab.json
    python tools/build_rmg_dataset.py --out C:/Users/ZackA/homm3-data/rmg_pretrain/pilot --n 300 --jobs 8
    python tools/build_rmg_dataset.py --classic ../reference/maps --out C:/Users/ZackA/homm3-data/classic

Sampling grid (the settings follow from the map's seed; the map itself does not, so keep the .vmap):
  map k (seed = --seed + k) gets combo k mod 8 of {36, 72, 108, 144} x {surface only, +underground},
  and the next template of that combo's list (every VCMI/HotA template valid for that size and level
  count, shuffled once with --seed, then cycled), so templates are covered evenly. Player count, water
  and monster strength are left to the RMG (random within the template's limits) and recorded from
  the result.

Per map, under --out:
  layers/rmg_<seed>.npz   layers from h3m/layers.py (terrain, road, river, obj, owner, guard,
                          blocked, visit, objects, templates)
  vmap/rmg_<seed>.vmap    the raw map (only with --keep-vmap)
  manifest.jsonl          one line per map: source=random, seed, settings, template, players,
                          water share, object counts, ok / error, seconds
  plan.json               the grid (templates per combo) used, for reproducing
Re-running with the same --out skips seeds already done (resume).

--classic DIR encodes .h3m maps with the same layers and vocabulary (source=classic).
--reencode rebuilds layers/ from kept vmap/ files when the layer format changes.
"""
import argparse
import json
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from h3m import layers as LY  # noqa: E402
from h3m.vmap import read_vmap  # noqa: E402

SIZES = (36, 72, 108, 144)
LEVELS = (1, 2)
COMBOS = [(s, lv) for s in SIZES for lv in LEVELS]
MAPSUPPORT = Path.home() / "OneDrive" / "Documents" / "My Games" / "vcmi" / "Mods" / "hota" / "mods" / "mapSupport" / "mod.json"


def lax_json(text):
    import re
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


def mapsupport_hota(path=MAPSUPPORT):
    d = lax_json(Path(path).read_text(encoding="utf-8"))
    return d["settings"]["mapFormat"]["hornOfTheAbyss"]


def build_vocab():
    from vcmi_rmg import Vcmi
    vc = Vcmi()
    vocab = LY.build_vocab(vc.object_ids(), mapsupport_hota())
    LY.VOCAB_PATH.write_text(json.dumps(vocab, indent=1), encoding="utf-8")
    print(f"{len(vocab['tokens'])} tokens -> {LY.VOCAB_PATH}")


def make_grid(seed):
    from vcmi_rmg import Vcmi
    vc = Vcmi()
    grid = {}
    for size, lv in COMBOS:
        opt = vc.options(size=size, levels=lv)
        names = sorted(tid for tid, _ in vc.possible_templates(opt))  # ids, e.g. "vcmi:Jebus Cross"
        random.Random(f"{seed}/{size}/{lv}").shuffle(names)
        grid[f"{size}x{lv}"] = names
    return grid


def plan_item(k, base_seed, grid):
    size, lv = COMBOS[k % len(COMBOS)]
    names = grid[f"{size}x{lv}"]
    return {"seed": base_seed + k, "size": size, "levels": lv,
            "template": names[(k // len(COMBOS)) % len(names)]}


def summarize(m, stats):
    h = m["header"]["vcmi"]
    pl = h.get("players", {})
    import numpy as np
    return {"players": len(pl), "human_slots": sum(1 for p in pl.values() if p.get("canPlay") == "PlayerOrAI"),
            "objects": stats["objects"], "unknown_objects": stats["unknown_objects"],
            "unknown_names": dict(list(stats["unknown_names"].items())[:10]),
            "anchor_overlaps": stats["anchor_overlaps"]}


# ------------------------------------------------------------------ worker
RECYCLE_AFTER = 200  # maps per worker process before it restarts
def worker(out: Path, keep_vmap: bool):
    from vcmi_rmg import Vcmi
    import numpy as np
    items = [json.loads(line) for line in sys.stdin.read().splitlines() if line.strip()]
    vc = Vcmi()
    vocab, ai = LY.load_vocab(), LY.load_creature_ai()
    (out / "layers").mkdir(parents=True, exist_ok=True)
    vdir = out / ("vmap" if keep_vmap else "tmp")
    vdir.mkdir(parents=True, exist_ok=True)
    for n_done, it in enumerate(items):
        if n_done >= RECYCLE_AFTER:
            return 3  # fresh process: long-lived workers hit "bad allocation" and corrupt saves (v1 run)
        rec = {"id": f"rmg_{it['seed']}", "source": "random", **it, "roads": [1, 2, 3]}
        t0 = time.time()
        stage = "generate"
        try:
            opt = vc.options(size=it["size"], levels=it["levels"], template=it["template"])
            cmap = vc.generate(opt, it["seed"])
            stage = "save"
            vpath = vdir / f"{rec['id']}.vmap"
            vc.save(cmap, vpath)
            vc.free_map(cmap)
            stage = "encode"
            m = read_vmap(vpath)
            L, stats = LY.encode(m, vocab, ai)
            LY.save_npz(out / "layers" / f"{rec['id']}.npz", L)
            water = float((L["terrain"][0] == 8).mean())
            rec["template_name"] = vc.template_of(opt)
            rec.update(summarize(m, stats), water_share=round(water, 3),
                       npz_bytes=(out / "layers" / f"{rec['id']}.npz").stat().st_size,
                       vmap_bytes=vpath.stat().st_size)
            if not keep_vmap:
                vpath.unlink()
            rec.update(ok=True, seconds=round(time.time() - t0, 2))
        except (OSError, ValueError, RuntimeError, KeyError) as e:
            msg = vc.last_error if isinstance(e, OSError) and vc.last_error else f"{type(e).__name__}: {e}"
            rec.update(ok=False, stage=stage, error=msg, seconds=round(time.time() - t0, 2))
            print(json.dumps(rec), flush=True)
            if stage in ("generate", "save"):
                return 3  # restart: library state after a C++ exception is not trusted
            continue
        print(json.dumps(rec), flush=True)
    return 0


# ------------------------------------------------------------------ driver
def run(args):
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    plan_path = out / "plan.json"
    if plan_path.exists():
        plan = json.loads(plan_path.read_text())
        if plan["seed"] != args.seed:
            sys.exit(f"{plan_path} was made with --seed {plan['seed']}; use the same seed or a new --out")
    else:
        plan = {"seed": args.seed, "grid": make_grid(args.seed), "combos": COMBOS}
        plan_path.write_text(json.dumps(plan, indent=1))
    grid = plan["grid"]
    man_path = out / "manifest.jsonl"
    done = set()
    if man_path.exists():
        for line in man_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("ok"):
                done.add(r["seed"])
    items = [plan_item(k, args.seed, grid) for k in range(args.start, args.start + args.n)]
    items = [it for it in items if it["seed"] not in done]
    print(f"{len(items)} maps to build ({len(done)} already done) -> {out}", flush=True)
    manifest = open(man_path, "a", encoding="utf-8")
    lock = threading.Lock()
    st = {"ok": 0, "fail": 0, "t0": time.time()}
    cmd = [sys.executable, str(HERE), "--worker", "--out", str(out)] + (["--keep-vmap"] if args.keep_vmap else [])

    def record(rec):
        with lock:
            manifest.write(json.dumps(rec) + "\n")
            manifest.flush()
            st["ok" if rec["ok"] else "fail"] += 1
            n = st["ok"] + st["fail"]
            if not rec["ok"] or n % 25 == 0:
                rate = n / max(1e-9, time.time() - st["t0"]) * 60
                line = f"[{n}/{len(items)}] ok {st['ok']} fail {st['fail']} {rate:.1f} maps/min"
                if not rec["ok"]:
                    line += f" | FAIL {rec['id']} {rec['template']} {rec['size']}x{rec['levels']}: {rec.get('error')}"
                print(line.encode("ascii", "replace").decode(), flush=True)

    def chunk(todo):
        while todo:
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            p.stdin.write("\n".join(json.dumps(it) for it in todo))
            p.stdin.close()
            seen = set()
            for line in p.stdout:
                if line.startswith("{"):
                    rec = json.loads(line)
                    seen.add(rec["seed"])
                    record(rec)
            p.wait()
            todo = [it for it in todo if it["seed"] not in seen]
            if p.returncode not in (0, 3) and todo:
                it = todo.pop(0)
                record({"id": f"rmg_{it['seed']}", "source": "random", **it, "ok": False, "stage": "crash",
                        "error": f"worker crashed (exit {p.returncode})"})

    # balance by expected cost (~ tiles): largest first, each to the least-loaded worker
    loads, chunks = [0.0] * args.jobs, [[] for _ in range(args.jobs)]
    for it in sorted(items, key=lambda it: -it["size"] ** 2 * it["levels"]):
        i = loads.index(min(loads))
        chunks[i].append(it)
        loads[i] += it["size"] ** 2 * it["levels"]
    threads = [threading.Thread(target=chunk, args=(c,)) for c in chunks if c]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    el = time.time() - st["t0"]
    print(f"done: {st['ok']} ok, {st['fail']} failed in {el:.0f}s "
          f"({(st['ok'] + st['fail']) / max(el, 1e-9) * 60:.1f} maps/min) -> {out}")


def _reencode_one(job):
    out, rid = job
    try:
        m = read_vmap(out / "vmap" / f"{rid}.vmap")
        L, stats = LY.encode(m, _RE["vocab"], _RE["ai"])
        LY.save_npz(out / "layers" / f"{rid}.npz", L)
        return rid, dict(summarize(m, stats), npz_bytes=(out / "layers" / f"{rid}.npz").stat().st_size), None
    except Exception as e:  # noqa: BLE001 - report every map
        return rid, None, f"{type(e).__name__}: {e}"


_RE = {}


def _reencode_init():
    _RE["vocab"], _RE["ai"] = LY.load_vocab(), LY.load_creature_ai()


def reencode(args):
    """Rebuild layers/*.npz from kept vmap/*.vmap (after a change to the layer format)."""
    from multiprocessing import Pool
    out = Path(args.out).resolve()
    man = out / "manifest.jsonl"
    recs = [json.loads(line) for line in man.read_text(encoding="utf-8").splitlines()]
    ids = sorted({r["id"] for r in recs if r.get("ok") and (out / "vmap" / f"{r['id']}.vmap").exists()})
    upd, errs, t0 = {}, {}, time.time()
    with Pool(args.jobs, initializer=_reencode_init) as pool:
        for i, (rid, info, err) in enumerate(pool.imap_unordered(_reencode_one, [(out, r) for r in ids],
                                                                 chunksize=16), 1):
            if err:
                errs[rid] = err
            else:
                upd[rid] = info
            if i % 1000 == 0:
                print(f"[{i}/{len(ids)}] {i / (time.time() - t0) * 60:.0f} maps/min", flush=True)
    for r in recs:
        if r.get("ok") and r["id"] in upd:
            r.update(upd[r["id"]])
    man.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    print(f"re-encoded {len(upd)} maps in {out} ({time.time() - t0:.0f}s), {len(errs)} errors")
    for rid, e in list(errs.items())[:10]:
        print(" ", rid, e)


def classic(args):
    from h3m import read_map
    out = Path(args.out).resolve()
    (out / "layers").mkdir(parents=True, exist_ok=True)
    vocab, ai = LY.load_vocab(), LY.load_creature_ai()
    with open(out / "manifest.jsonl", "w", encoding="utf-8") as man:
        for f in sorted(Path(args.classic).glob("*.h3m")):
            rec = {"id": f.stem, "source": "classic", "file": f.name}
            try:
                m = read_map(f)
                L, stats = LY.encode(m, vocab, ai)
                LY.save_npz(out / "layers" / f"{f.stem}.npz", L)
                rec.update(ok=True, size=stats["size"], levels=stats["levels"], objects=stats["objects"],
                           unknown_objects=stats["unknown_objects"], unknown_names=stats["unknown_names"],
                           anchor_overlaps=stats["anchor_overlaps"])
            except Exception as e:  # noqa: BLE001 - report every map
                rec.update(ok=False, error=f"{type(e).__name__}: {e}")
            man.write(json.dumps(rec) + "\n")
    print(f"classic -> {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(Path.home() / "homm3-data" / "rmg_pretrain" / "pilot"))
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--start", type=int, default=0, help="first map index k (seed = --seed + k)")
    ap.add_argument("--seed", type=int, default=100000)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--keep-vmap", action="store_true", help="keep the raw .vmap files")
    ap.add_argument("--build-vocab", action="store_true")
    ap.add_argument("--classic", help="folder of .h3m maps to encode with the same layers")
    ap.add_argument("--reencode", action="store_true", help="rebuild layers from kept .vmap files in --out")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.worker:
        sys.exit(worker(Path(args.out), args.keep_vmap))
    if args.build_vocab:
        return build_vocab()
    if args.classic:
        return classic(args)
    if args.reencode:
        return reencode(args)
    run(args)


if __name__ == "__main__":
    main()
