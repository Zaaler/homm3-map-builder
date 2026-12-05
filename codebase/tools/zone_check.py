"""Check the derived zone layer (task 0.4) against known templates and on rendered classic maps.

    python tools/zone_check.py [--n 600] [--render 20]

VCMI maps record their RMG template. A template's land zones joined by an unguarded connection
(type "wide", or guard 0) form one region of free movement, so the expected region count is the
number of land zones after merging along those connections. Our segmentation (mapgen.zones) is
compared with it: all zones, and "major" zones (>= 1% of the level's tiles; smaller pockets are
treasure nooks and gaps between obstacles). Renders `--render` classic train/val maps with zone
colours to `reports/phase0_zones/`. Writes `reports/phase0_zones.json`.
"""
import argparse
import glob
import json
import random
import re
import sys
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
ROOT = HERE.parents[2]
DATA = Path.home() / "homm3-data"
VCMI_RMG = Path("C:/Program Files/VCMI/Mods/vcmi/Content/config/rmg")
HOTA_TPL = Path.home() / "OneDrive" / "Documents" / "My Games" / "vcmi" / "Mods" / "hota" / "mods" / "templates" / "content.zip"


def lax_json(text):
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


def load_templates():
    out = {}
    for f in VCMI_RMG.rglob("*.json"):
        try:
            for k, v in lax_json(f.read_text(encoding="utf-8")).items():
                if isinstance(v, dict) and "zones" in v:
                    out[k] = v
        except Exception:  # noqa: BLE001 - skip files that are not templates
            pass
    if HOTA_TPL.exists():
        z = zipfile.ZipFile(HOTA_TPL)
        for n in z.namelist():
            if n.lower().endswith(".json"):
                try:
                    for k, v in lax_json(z.read(n).decode("utf-8")).items():
                        if isinstance(v, dict) and "zones" in v:
                            out[k] = v
                except Exception:  # noqa: BLE001
                    pass
    return out


def expected_regions(t):
    zones = {str(k): v for k, v in t["zones"].items() if v.get("type") != "water"}
    parent = {k: k for k in zones}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for c in t.get("connections", []):
        a, b = str(c.get("a")), str(c.get("b"))
        if a in zones and b in zones and (c.get("type") == "wide" or c.get("guard", 1) == 0):
            parent[find(a)] = find(b)
    return len(zones), len({find(k) for k in zones})


def render_zones(npz, out):
    from PIL import Image
    d = np.load(npz)
    zone, ter = d["zone"], d["terrain"]
    rng = np.random.default_rng(0)
    pal = rng.integers(60, 255, (int(zone.max()) + 1, 3)).astype(np.uint8)
    imgs = []
    for z in range(zone.shape[0]):
        img = np.zeros(zone[z].shape + (3,), np.uint8) + 25
        img[ter[z] == 8] = (20, 50, 120)
        img[zone[z] > 0] = pal[zone[z][zone[z] > 0]]
        imgs.append(img)
    im = np.concatenate(imgs, 1)
    Image.fromarray(im).resize((im.shape[1] * 3, im.shape[0] * 3), Image.NEAREST).save(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--render", type=int, default=20)
    a = ap.parse_args()
    tpls = load_templates()
    man = {json.loads(l)["id"]: json.loads(l) for l in
           (DATA / "rmg_pretrain" / "v1" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()}
    have = sorted(Path(p).stem for p in glob.glob(str(DATA / "ds" / "vcmi" / "*.npz")))
    pick = random.Random(0).sample(have, min(a.n, len(have)))
    rows, missing = [], 0
    for rid in pick:
        r = man.get(rid)
        name = r["template"].split(":", 1)[1] if r else None
        t = tpls.get(name)
        if t is None:
            missing += 1
            continue
        d = np.load(DATA / "ds" / "vcmi" / f"{rid}.npz")
        g = json.loads(str(d["zone_graph"]))
        S = int(d["terrain"].shape[1])
        major = sum(1 for n in g["nodes"] if n["size"] >= S * S / 100)
        nz, exp = expected_regions(t)
        rows.append({"id": rid, "template": name, "size": S, "levels": int(d["terrain"].shape[0]),
                     "template_zones": nz, "expected_regions": exp, "zones": len(g["nodes"]), "major": major})
    exp = np.array([r["expected_regions"] for r in rows])
    maj = np.array([r["major"] for r in rows])
    allz = np.array([r["zones"] for r in rows])
    summ = {"maps": len(rows), "template_not_found": missing,
            "major_exact": round(float((maj == exp).mean()), 3), "major_within_1": round(float((abs(maj - exp) <= 1).mean()), 3),
            "major_corr": round(float(np.corrcoef(maj, exp)[0, 1]), 3),
            "major_mean_ratio": round(float((maj / np.maximum(exp, 1)).mean()), 3),
            "all_zones_mean_ratio": round(float((allz / np.maximum(exp, 1)).mean()), 3),
            "expected_mean": round(float(exp.mean()), 2), "major_mean": round(float(maj.mean()), 2)}
    outdir = ROOT / "reports" / "phase0_zones"
    outdir.mkdir(parents=True, exist_ok=True)
    cls = sorted(glob.glob(str(DATA / "ds" / "classic" / "*.npz")))
    for p in random.Random(1).sample(cls, min(a.render, len(cls))):
        render_zones(p, outdir / (Path(p).stem.replace(" ", "_") + ".png"))
    classic_stats = []
    for p in cls:
        d = np.load(p)
        g = json.loads(str(d["zone_graph"]))
        S = int(d["terrain"].shape[1])
        classic_stats.append({"zones": len(g["nodes"]), "major": sum(1 for n in g["nodes"] if n["size"] >= S * S / 100),
                              "guard_edges": sum(1 for e in g["edges"] if e["kind"] == "guard")})
    summ["classic_major_mean"] = round(float(np.mean([c["major"] for c in classic_stats])), 2)
    summ["classic_zones_mean"] = round(float(np.mean([c["zones"] for c in classic_stats])), 2)
    (ROOT / "reports" / "phase0_zones.json").write_text(json.dumps({"summary": summ, "rows": rows}, indent=1),
                                                         encoding="utf-8")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
