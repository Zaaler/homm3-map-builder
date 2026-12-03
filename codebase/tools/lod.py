"""Read-only access to HoMM3 .lod archives (H3bitmap.lod, HotA.lod).

    python tools/lod.py <archive.lod> [--list PATTERN] [--extract NAME --out FILE]

Layout: "LOD\0", u32 type, u32 count, 80 bytes pad, then from offset 92 count entries of
(name[16], offset u32, size u32, type u32, csize u32); csize>0 means zlib-compressed.
The archive is only read; nothing in the game install is changed.
"""
import argparse
import fnmatch
import struct
import sys
import zlib


def entries(path):
    with open(path, "rb") as fh:
        head = fh.read(92)
        assert head[:4] == b"LOD\0", "not a LOD archive"
        n = struct.unpack_from("<I", head, 8)[0]
        raw = fh.read(32 * n)
    out = {}
    for i in range(n):
        name, off, size, typ, csize = struct.unpack_from("<16sIIII", raw, 32 * i)
        name = name.split(b"\0", 1)[0].decode("latin-1")
        out[name.upper()] = (off, size, csize)
    return out


def read(path, name):
    off, size, csize = entries(path)[name.upper()]
    with open(path, "rb") as fh:
        fh.seek(off)
        data = fh.read(csize or size)
    return zlib.decompress(data) if csize else data


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("lod")
    ap.add_argument("--list")
    ap.add_argument("--extract")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.list:
        for k in sorted(entries(a.lod)):
            if fnmatch.fnmatch(k, a.list.upper()):
                print(k)
    if a.extract:
        data = read(a.lod, a.extract)
        if a.out:
            open(a.out, "wb").write(data)
        else:
            sys.stdout.buffer.write(data)


if __name__ == "__main__":
    main()
