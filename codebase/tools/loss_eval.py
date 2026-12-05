"""Loss in bits per tile for a layout checkpoint (the experiments' and reports' loss unit).

    python tools/loss_eval.py --ckpt <run>/best.pt [--split val|test] [--source classic|vcmi] [--t 16]
        [--out file.json]

The masked-diffusion negative log-likelihood bound per tile, for a linear absorbing schedule,
is the integral over the mask rate t in (0, 1] of the mean cross-entropy over the hidden items.
It is estimated with --t midpoint values (default 16), summed over the three channels (terrain,
road, river) and converted to bits (/ ln 2): bits per tile, lower is better. Every level is used
whole, without crops, in its own size bucket. Conditions given: source label, size, underground,
players; features and sketch are dropped (the unconditional "classic" setting). The masks are
fixed by a seed, so checkpoints are compared on the same masks.

--split test reads the 34 classic test maps from the game folder into a temporary pack
(<D>/pack/test_tmp, outside the repo). Use it once, for the final model's reported number only.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from mapgen.learned import model as M  # noqa: E402
from mapgen.learned.data import LayoutSet, canvas, pack  # noqa: E402
from eval_layout import load_model  # noqa: E402

DATA = Path.home() / "homm3-data"
DROP = ("features", "sketch")


def test_pack():
    from evaluate import CLASSIC_DIR, split_names
    from h3m import read_map
    from mapgen import dataset as DS
    from mapgen.features import features
    out = DATA / "pack" / "test_tmp"
    out.mkdir(parents=True, exist_ok=True)
    index, off = [], 0
    with open(out / "layout.u16", "wb") as f:
        for n in split_names("test"):
            r = DS.from_h3m(read_map(str(CLASSIC_DIR / n)))
            tiles = pack(r["terrain"], r["road"], r["river"])
            L, S, _ = tiles.shape
            f.write(np.ascontiguousarray(tiles).tobytes())
            meta = json.loads(str(r["meta"]))
            fv = features(r["terrain"], r["road"], r["river"], r["objects"]).round(4).tolist()
            for lv in range(L):
                index.append({"id": Path(n).stem, "offset": off, "size": S, "level": lv, "levels": L,
                              "source": "classic", "split": "test", "players": int(meta.get("players", 0)),
                              "features": fv, "template": None})
                off += S * S
    (out / "index.json").write_text(json.dumps({"tiles": off, "levels": index, "missing": []}), encoding="utf-8")
    return out


@torch.no_grad()
def bits_per_tile(model, ds, n_t=16, bs=8, device="cuda", seed=0):
    ts = (np.arange(n_t) + 0.5) / n_t
    rng = np.random.default_rng(seed)
    tot, per, n_lv = 0.0, np.zeros(M.N_CH), 0
    for S, idx in sorted(ds.by_size.items()):
        for i in range(0, len(idx), bs):
            b = M.to_device(ds.batch_items(idx[i:i + bs], canvas(S), rng, aug=False, whole=True), device)
            B = len(b["tiles"])
            drop = {k: torch.ones(B, dtype=torch.bool, device=device) for k in DROP}
            for t in ts:
                torch.manual_seed(int(seed * 1000 + t * 1e4))
                with torch.autocast("cuda", dtype=torch.float16):
                    _, pc = M.loss_fn(model, b, t=torch.full((B,), float(t), device=device), drop=drop)
                v = np.array([x.item() for x in pc]) / math.log(2) / n_t
                per += v * B
                tot += v.sum() * B
            n_lv += B
    return {"bits_per_tile": round(tot / n_lv, 4), "per_channel": [round(x / n_lv, 4) for x in per], "levels": n_lv,
            "t_points": n_t}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--split", choices=("val", "test"), default="val")
    ap.add_argument("--source", default="classic")
    ap.add_argument("--t", type=int, default=16)
    ap.add_argument("--out")
    a = ap.parse_args()
    model, ck = load_model(a.ckpt)
    d = test_pack() if a.split == "test" else DATA / "pack" / "v2"
    ds = LayoutSet(d, a.split, sources=[a.source])
    r = bits_per_tile(model, ds, a.t)
    r.update(ckpt=a.ckpt, step=ck["step"], split=a.split, source=a.source)
    print(json.dumps(r))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(r, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
