"""Compare two parsed maps after canonicalisation (task 0.1 round-trip: read A -> write B -> read B).

    from h3m.canon import compare
    diffs = compare(a, b)          # [] when every field of `a` is preserved in `b`

`a` may be an older format than `b` (up-conversion). Every leaf of `a` must exist in `b` with the
same value, except for these canonical equivalences:
  * bitmasks that grew: `a`'s bytes are a prefix of `b`'s;
  * RoE one-byte artifact/creature "none" 0xFF == 0xFFFF;
  * counters of lists (`k#`) and lists that were padded to a longer fixed length: `a`'s items are a
    prefix of `b`'s;
  * fields of the old format that the new layout does not have are reported as `dropped`.
Version words and the trailer are ignored.
"""
IGNORE = {"version", "hota_sub", "trailer"}
ROE_ID_KEYS = {"art", "creature"}


def compare(a, b, limit=50):
    diffs = []

    def walk(x, y, path):
        if len(diffs) >= limit:
            return
        if isinstance(x, dict):
            if not isinstance(y, dict):
                diffs.append((path, "type", type(y).__name__))
                return
            for k, v in x.items():
                if not path and k in IGNORE:
                    continue
                if k.endswith("#"):
                    continue  # list lengths are compared through the lists
                if k not in y:
                    diffs.append((f"{path}.{k}", "dropped", _short(v)))
                    continue
                walk(v, y[k], f"{path}.{k}" if path else k)
        elif isinstance(x, list):
            if not isinstance(y, list) or len(y) < len(x):
                diffs.append((path, "list", f"{len(x)} -> {len(y) if isinstance(y, list) else type(y).__name__}"))
                return
            for i, v in enumerate(x):
                walk(v, y[i], f"{path}[{i}]")
        elif isinstance(x, (bytes, bytearray)):
            if not isinstance(y, (bytes, bytearray)) or bytes(y[:len(x)]) != bytes(x) or (
                    len(y) > len(x) and path.endswith(("pad", "garbage"))):
                diffs.append((path, "bytes", f"{bytes(x)[:12].hex()} -> {bytes(y)[:12].hex() if isinstance(y, (bytes, bytearray)) else y}"))
        else:
            if x == y:
                return
            leaf = path.rsplit(".", 1)[-1]
            if leaf in ROE_ID_KEYS and x == 0xFF and y == 0xFFFF:
                return
            if isinstance(x, tuple) and isinstance(y, tuple) and tuple(x) == tuple(y):
                return
            diffs.append((path, "value", f"{_short(x)} -> {_short(y)}"))

    walk(a, b, "")
    return diffs


def _short(v):
    s = repr(v)
    return s if len(s) < 60 else s[:57] + "..."
