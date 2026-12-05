"""Rebuild the data tables the writer uses from non-test maps only (task 0.7: test maps untouched).

    python tools/build_tables.py

* `mapgen/data/library.json` + `header_defaults.json` (mapgen.library.harvest): object templates
  and sample bodies, harvested from every classic train/val map up-converted to HotA 1.8.0
  (h3m.upgrade), the 4 HotA random maps, and the HotA mod's maps that are not in the classic set.
* `mapgen/data/tiles.json` (mapgen.tiles.build): the autotiler's neighbour-pattern tables, from
  the classic train/val maps and the HotA random maps (genuine editor/game sprite choices).
Both used to be built from all 334 classic maps (before the splits existed).
"""
import gzip
import hashlib
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from h3m import decode, load_bytes  # noqa: E402
from h3m.upgrade import upgrade  # noqa: E402
from mapgen import library as L  # noqa: E402
from mapgen import tiles as TL  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "GOG Galaxy" / "Games" / "HoMM 3 Complete"
SPLITS = Path(__file__).resolve().parents[1] / "splits"
HOTA_ZIPS = Path.home() / "OneDrive" / "Documents" / "My Games" / "vcmi" / "Mods" / "hota" / "mods" / "maps" / "Mods"


def train_val_files():
    names = []
    for s in ("classic_train", "classic_val"):
        names += [x for x in (SPLITS / f"{s}.txt").read_text(encoding="utf-8").split("\n") if x]
    return [GAME / "Maps" / n for n in names]


def sources():
    """(name, raw bytes) of every allowed source map."""
    classic_md5 = {hashlib.md5(load_bytes(f)).hexdigest() for f in (GAME / "Maps").glob("*.h3m")}
    for f in train_val_files():
        yield "classic:" + f.name, load_bytes(f)
    for f in sorted((GAME / "random_maps").glob("*.h3m")):
        yield "hota-random:" + f.name, load_bytes(f)
    for z in ("famousMaps", "officialMaps"):
        zp = HOTA_ZIPS / z / "content.zip"
        if zp.exists():
            zf = zipfile.ZipFile(zp)
            for n in zf.namelist():
                if n.lower().endswith(".h3m"):
                    raw = zf.read(n)
                    raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
                    if hashlib.md5(raw).hexdigest() not in classic_md5:
                        yield f"hota-mod:{z}/{n}", raw


def upgraded():
    for name, raw in sources():
        u, _ = upgrade(decode(raw))
        yield name, u


def main():
    defaults = {}
    lib = L.harvest(upgraded(), defaults)
    L.LIB_PATH.write_text(json.dumps(L._enc(lib), separators=(",", ":")))
    L.DEFAULTS_PATH.write_text(json.dumps(L._enc(defaults), indent=1))
    print(len(lib), "object types,", sum(len(e["templates"]) for e in lib.values()), "templates ->", L.LIB_PATH)
    TL.build([str(f) for f in train_val_files()] + [str(f) for f in sorted((GAME / "random_maps").glob("*.h3m"))])


if __name__ == "__main__":
    main()
