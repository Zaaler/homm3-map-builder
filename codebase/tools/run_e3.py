"""Experiment 3: sampling modes, on classic training and classic test references.

    python tools/run_e3.py --out <D>/eval/e3 [--refs 8] [--n 12] [--seed 0]

Writes one folder of maps per configuration (default models, see mapgen/data/default_models.json):
  uncond_g{1,2,4,7}       tools/generate.py, "classic" label, guidance 1/2/4/7, --n maps each
                          (sizes cycle 36/72/108/144, underground share 0.5)
  feature_{train,test}    tools/prefgen.py feature mode, --per-map, one reference drawn per map
  remix{25,50,75}_{train,test}  prefgen remix, noise 0.25/0.5/0.75, one map per reference
  inpaint_{train,test}    prefgen inpaint (start areas within 12 tiles kept), one map per reference
References: --refs classic train maps and --refs classic test maps, drawn with --seed among maps of
size <= 144 (larger maps need sliding windows; they are kept out so the modes are compared on the
model's native sizes). The test references are read from the game folder (read-only) and only used
here, for the reported numbers. Score afterwards with tools/evaluate.py --ref test (sources.json in the
remix / inpaint folders gives the distance to each map's own source).
"""
import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from evaluate import CLASSIC_DIR, split_names  # noqa: E402
from h3m import read_map  # noqa: E402


def pick(split, k, rng):
    names = split_names(split)
    rng.shuffle(names)
    out = []
    for n in names:
        try:
            if read_map(str(CLASSIC_DIR / n))["header"]["size"] <= 144:
                out.append(str(CLASSIC_DIR / n))
        except Exception as e:  # unreadable maps are skipped (logged)
            print("skip", n, e, flush=True)
        if len(out) == k:
            break
    return out


def run(cmd):
    print(" ".join(cmd), flush=True)
    subprocess.run([sys.executable, *cmd], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--refs", type=int, default=8)
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)
    refs = {"train": pick("train", a.refs, rng), "test": pick("test", a.refs, rng)}
    (out / "references.json").write_text(json.dumps(refs, indent=1), encoding="utf-8")
    T = str(HERE.parent)
    done = lambda d: (out / d).exists() and any((out / d).glob("*.h3m"))  # noqa: E731
    for g in (1, 2, 4, 7):
        d = f"uncond_g{g}"
        if not done(d):
            run([f"{T}/generate.py", "--out", str(out / d), "--n", str(a.n), "--guidance", str(g),
                 "--seed", str(a.seed), "--prefix", d, "--no-load"])
    for sp, rs in refs.items():
        d = f"feature_{sp}"
        if not done(d):
            run([f"{T}/prefgen.py", *rs, "--out", str(out / d), "--n", str(a.n), "--mode", "feature",
                 "--per-map", "--seed", str(a.seed), "--prefix", f"{d}_"])
        for noise in (0.25, 0.5, 0.75):
            d = f"remix{int(noise * 100)}_{sp}"
            if not done(d):
                for i, r in enumerate(rs):
                    run([f"{T}/prefgen.py", r, "--out", str(out / d), "--n", "1", "--mode", "remix",
                         "--noise", str(noise), "--seed", str(a.seed * 100 + i), "--prefix", f"{d}_{i:02d}_"])
        d = f"inpaint_{sp}"
        if not done(d):
            for i, r in enumerate(rs):
                run([f"{T}/prefgen.py", r, "--out", str(out / d), "--n", "1", "--mode", "inpaint",
                     "--seed", str(a.seed * 100 + i), "--prefix", f"{d}_{i:02d}_"])


if __name__ == "__main__":
    main()
