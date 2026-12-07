"""Preview grid of a folder of generated maps, rendered with the game's sprites (surface level).

    python tools/render_grid.py DIR --out grid.png [--k 4] [--cols 2] [--tile 600] [--title "..."]

Takes the first --k maps of DIR in name order (a fixed, unselected sample), renders each surface
level with tools/render_map.py, scales it to --tile px and tiles them --cols wide, with the file
name under each map.
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--tile", type=int, default=600)
    ap.add_argument("--title", default="")
    a = ap.parse_args()
    maps = sorted(Path(a.dir).glob("*.h3m"))[: a.k]
    rows = -(-len(maps) // a.cols)
    head = 36 if a.title else 0
    lab = 24
    grid = Image.new("RGB", (a.cols * a.tile, head + rows * (a.tile + lab)), "white")
    d = ImageDraw.Draw(grid)
    if a.title:
        d.text((8, 10), a.title, fill="#191919")
    with tempfile.TemporaryDirectory() as tmp:
        for i, m in enumerate(maps):
            png = Path(tmp) / f"{i}.png"
            subprocess.run([sys.executable, str(HERE.parent / "render_map.py"), str(m), "--level", "0", "--out", str(png)],
                           check=True, capture_output=True)
            im = Image.open(png).convert("RGB")
            im.thumbnail((a.tile, a.tile))
            x, y = (i % a.cols) * a.tile, head + (i // a.cols) * (a.tile + lab)
            grid.paste(im, (x, y))
            d.text((x + 6, y + a.tile + 5), m.name, fill="#666666")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    grid.save(a.out, optimize=True)
    print(a.out)


if __name__ == "__main__":
    main()
