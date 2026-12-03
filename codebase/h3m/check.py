"""Parse every .h3m in the given folders/files and verify an exact round-trip.

    python -m h3m.check reference/maps [more paths] [--zip path/to/content.zip ...]

A map passes when (1) it parses with no error, (2) the only bytes left after the
last section are zero padding, and (3) encode(decode(x)) == x byte for byte.
Exit code 0 only if every map passes.
"""
import argparse
import collections
import io
import sys
import zipfile
from pathlib import Path

from . import decode, encode, load_bytes
from .features import FORMAT_NAMES, HOTA


def iter_maps(paths, zips):
    for p in paths:
        p = Path(p)
        files = sorted(p.rglob("*.h3m")) if p.is_dir() else [p]
        for f in files:
            yield str(f), load_bytes(f)
    for z in zips:
        zf = zipfile.ZipFile(z)
        for n in sorted(zf.namelist()):
            if n.lower().endswith(".h3m"):
                data = zf.read(n)
                import gzip
                if data[:2] == b"\x1f\x8b":
                    data = gzip.decompress(data)
                yield f"{z}!{n}", data


def check_one(raw: bytes):
    d = decode(raw)
    trailer = d.get("trailer", b"")
    if any(trailer):
        return d, f"non-zero trailer of {len(trailer)} bytes (parse ended early?)"
    if encode(d) != raw:
        return d, "round-trip bytes differ"
    return d, None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--zip", action="append", default=[])
    ap.add_argument("-v", action="store_true", help="list every failure")
    a = ap.parse_args(argv)
    stats = collections.Counter()
    fails = collections.defaultdict(list)
    trailers = collections.Counter()
    for name, raw in iter_maps(a.paths, a.zip):
        ver = int.from_bytes(raw[:4], "little")
        key = FORMAT_NAMES.get(ver, hex(ver))
        if ver == HOTA:
            key += str(int.from_bytes(raw[4:8], "little"))
        try:
            d, err = check_one(raw)
            trailers[len(d.get("trailer", b""))] += 1
        except Exception as e:  # noqa: BLE001 - report every failure kind
            err = f"{type(e).__name__}: {e}"
        stats[(key, err is None)] += 1
        if err:
            fails[err.split(" at ")[0][:70]].append(name)
    total = sum(stats.values())
    ok = sum(v for (k, good), v in stats.items() if good)
    for key in sorted({k for k, _ in stats}):
        print(f"{key:8s} pass {stats[(key, True)]:4d}  fail {stats[(key, False)]:4d}")
    print(f"TOTAL    pass {ok}/{total}")
    print("trailer lengths:", dict(trailers))
    for err, names in sorted(fails.items(), key=lambda x: -len(x[1])):
        print(f"  [{len(names)}] {err}")
        for n in names[: (len(names) if a.v else 3)]:
            print("       ", Path(n.split("!")[-1]).name)
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
