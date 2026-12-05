"""Up-convert any parsed map (RoE / AB / SoD / older HotA) to HotA 1.8.0 (version 0x20, subrev 9).

    from h3m.upgrade import upgrade
    new, report = upgrade(read_map("old.h3m"))      # dict ready for write_map
    python -m h3m.upgrade --build                    # rebuild mapgen/data/upgrade_defaults.json

How: the map is re-encoded with the sub-9 layout (the same bidirectional description in
format.py / objects.py) by `UpgradeCodec`, which supplies every field the old format lacks.
A missing field takes its *default*: the most common value of that field (same path, same object
class) in genuine HotA 1.8.0 maps (`upgrade_defaults.json`, built from the classic train/val maps
saved by HotA 1.8.0 and the HotA mod's maps that are not in the classic set; never test maps).
Bitmasks that grow keep their meaning:
  * allowed heroes (bit = allowed): new heroes allowed;
  * allowed factions (bit = allowed): new factions allowed only if every old faction was allowed;
  * banned artifacts / spells / skills / combined artifacts (bit = banned): new entries not banned.
RoE stores artifact and creature ids in one byte with 0xFF for "none"; it becomes 0xFFFF.
The report counts every defaulted field so the audit can list what a conversion invented.
"""
import collections
import json
from pathlib import Path

from .codec import Codec, FormatError
from .features import features_for, HOTA
from .format import h3m_body

TARGET_SUB = 9
DEFAULTS_PATH = Path(__file__).resolve().parents[1] / "mapgen" / "data" / "upgrade_defaults.json"
GROW_ALLOWED = {"allowed_heroes"}
GROW_ALL_OR_NOTHING = {"allowed_factions", "factions"}
GROW_NOT_BANNED = {"allowed_artifacts", "allowed_spells", "allowed_skills", "combined_arts_disabled"}
ROE_ID_KEYS = {"art", "creature"}


class _PathMixin:
    """Tracks where the codec is: 'header.players[].allowed_factions', 'objects[]#54.count'."""

    def _init_path(self):
        self.path, self.templates, self.obj_cls = [], [], None

    def key(self, k):
        p = list(self.path)
        if p and p[0] == "objects[]" and self.obj_cls is not None:
            p[0] = f"objects[]#{self.obj_cls}"
        return ".".join(p + [str(k)])

    def _note_template(self, d, k, v):
        if k == "template" and self.path == ["objects[]"] and v < len(self.templates):
            self.obj_cls = self.templates[v]["id"]

    def sub(self, d, k, fn, *args):
        self.path.append(k)
        try:
            return super().sub(d, k, fn, *args)
        finally:
            self.path.pop()

    def items(self, d, k, count, fn, *args):
        self.path.append(k + "[]")
        try:
            return super().items(d, k, count, fn, *args)
        finally:
            self.path.pop()
            if k == "objects":
                self.obj_cls = None

    def counted(self, d, k, width, fn, *args):
        out = super().counted(d, k, width, fn, *args)
        if k == "templates":
            self.templates = d[k]
        return out


class RecordCodec(_PathMixin, Codec):
    """Read mode; records (path, value) of every leaf."""

    def __init__(self, data, rec):
        super().__init__(data)
        self._init_path()
        self.rec = rec

    def _leaf(self, k, v):
        self.rec[self.key(k)][_freeze(v)] += 1

    def _num(self, kind, d, k):
        v = super()._num(kind, d, k)
        self._note_template(d, k, v)
        self._leaf(k, v)
        return v

    def raw(self, d, k, n):
        v = super().raw(d, k, n)
        if n <= 64:
            self._leaf(k, v)
        return v

    def string(self, d, k):
        v = super().string(d, k)
        self._leaf(k, v if len(v) < 200 else "")
        return v

    def pos3(self, d, k):
        v = super().pos3(d, k)
        self._leaf(k, v)
        return v


def _freeze(v):
    if isinstance(v, (bytes, bytearray)):
        return "b:" + bytes(v).hex()
    if isinstance(v, tuple):
        return "t:" + ",".join(map(str, v))
    if isinstance(v, str):
        return "s:" + v
    return v


def _thaw(v):
    if isinstance(v, str):
        tag, body = v[:2], v[2:]
        if tag == "b:":
            return bytes.fromhex(body)
        if tag == "t:":
            return tuple(int(x) for x in body.split(",")) if body else ()
        if tag == "s:":
            return body
    return v


class UpgradeCodec(_PathMixin, Codec):
    """Write mode with the target features; fills missing fields (see module doc)."""

    def __init__(self, src_features, defaults):
        super().__init__()
        self._init_path()
        self.src = src_features
        self.defaults = defaults
        self.filled = collections.Counter()
        self.grown = collections.Counter()

    def _default(self, k, fallback):
        key = self.key(k)
        self.filled[key] += 1
        if key in self.defaults:
            return _thaw(self.defaults[key])
        generic = ".".join(p for p in key.split(".") if not p.startswith("objects[]#"))
        return _thaw(self.defaults[generic]) if generic in self.defaults else fallback

    def _num(self, kind, d, k):
        present = k < len(d) if isinstance(d, list) else k in d
        if not present:
            if k == "allowed_heroes#":
                d[k] = self.f.heroes_count
            elif k == "allowed_artifacts#":
                d[k] = self.f.artifacts_count
            else:
                d[k] = self._default(k, 0)
            if isinstance(d[k], (bytes, str, tuple)):
                d[k] = 0
        elif kind == "u16" and not self.src.ab and k in ROE_ID_KEYS and d[k] == 0xFF:
            d[k] = 0xFFFF
        v = super()._num(kind, d, k)
        self._note_template(d, k, v)
        return v

    def raw(self, d, k, n):
        if k not in d:
            v = self._default(k, bytes(n))
            d[k] = v if isinstance(v, bytes) and len(v) == n else bytes(n)
        elif len(d[k]) != n:
            d[k] = self._grow(k, d[k], n)
        return super().raw(d, k, n)

    def _grow(self, k, old, n):
        self.grown[self.key(k)] += 1
        old = bytes(old)
        if len(old) > n:
            if any(old[n:]):
                raise FormatError(f"{self.key(k)}: cannot shrink {len(old)} -> {n} bytes with bits set")
            return old[:n]
        if k in GROW_ALLOWED:
            return old + b"\xff" * (n - len(old))
        if k in GROW_ALL_OR_NOTHING:
            full = all(b == 0xFF for b in old[:-1]) and old[-1] in (0xFF, 0x7F, 0x3F, 0x1F, 0x0F, 0x07, 0x03, 0x01) \
                if self.src.factions_count % 8 else all(b == 0xFF for b in old)
            if len(old) == 1 and self.src.factions_count == 8:
                full = old[0] == 0xFF
            return old + (b"\xff" if full else b"\x00") * (n - len(old))
        if k in GROW_NOT_BANNED:
            return old + bytes(n - len(old))
        raise FormatError(f"{self.key(k)}: no rule to grow {len(old)} -> {n} bytes")

    def string(self, d, k):
        if k not in d:
            v = self._default(k, "")
            d[k] = v if isinstance(v, str) else ""
        return super().string(d, k)

    def pos3(self, d, k):
        if k not in d:
            v = self._default(k, (0, 0, 0))
            d[k] = v if isinstance(v, tuple) and len(v) == 3 else (0, 0, 0)
        return super().pos3(d, k)

    def sub(self, d, k, fn, *args):
        if k not in d:
            d[k] = {}
            self.filled[self.key(k) + "{}"] += 1
        return super().sub(d, k, fn, *args)

    def items(self, d, k, count, fn, *args):
        if k not in d:
            d[k] = []
        if len(d[k]) < count:
            self.filled[self.key(k) + f"[+{count - len(d[k])}]"] += 1
            d[k] = list(d[k]) + [{} for _ in range(count - len(d[k]))]
        elif len(d[k]) > count:
            raise FormatError(f"{self.key(k)}: {len(d[k])} items, target holds {count}")
        return super().items(d, k, count, fn, *args)

    def counted(self, d, k, width, fn, *args):
        if k not in d:
            d[k] = []
            self.filled[self.key(k) + "[]"] += 1
        return super().counted(d, k, width, fn, *args)


NO_SPELL = (0xFE, 0xFF)


def semantic_upgrade(d, src):
    """Fields whose structure (not just presence) changed between formats, converted in place:
      * hero experience: RoE/AB always store `exp` (0 = not set); SoD+ use `has_exp` + `exp`;
      * hero spell: AB stores one spell byte (0xFE/0xFF = none); SoD+ use `has_spells` + 9-byte mask;
      * RoE seer hut quest = one artifact (0xFF = none) -> mission 5 "return artifacts" with that
        artifact, no time limit, default texts.
    Used by `upgrade` and as the canonical form when comparing an old map with its conversion."""
    for o in d.get("objects", []):
        if "hero_type" in o and not src.sod:
            if "exp" in o:
                o["has_exp"] = int(o["exp"] != 0)
                if not o["exp"]:
                    del o["exp"]
            if src.ab and "spell" in o:
                sp = o.pop("spell")
                o["has_spells"] = int(sp not in NO_SPELL)
                if o["has_spells"]:
                    mask = bytearray(9)
                    mask[sp // 8] |= 1 << (sp % 8)
                    o["spells"] = bytes(mask)
        if not src.ab and "quests" in o:
            for q in o["quests"]:
                qq = q.get("quest", {})
                if set(qq) == {"art"}:
                    art = qq["art"]
                    if art == 0xFF:
                        q["quest"] = {"mission": 0}
                    else:
                        q["quest"] = {"mission": 5, "arts": [{"art": art}], "last_day": -1,
                                      "first_visit": "", "next_visit": "", "completed": ""}
                        q.pop("pad1", None)
    return d


def canonical(m):
    """Old-format map in the structure of the new format (for comparison with its conversion)."""
    import copy
    src = features_for(m["version"], m.get("hota_sub", -1) if m["version"] == HOTA else -1)
    return semantic_upgrade(copy.deepcopy(m), src)


def load_defaults(path=DEFAULTS_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))["defaults"]


def upgrade(m, defaults=None):
    """Parsed map dict (any format) -> (HotA 1.8.0 sub-9 dict, report). Input is not modified."""
    import copy
    defaults = defaults if defaults is not None else load_defaults()
    src = features_for(m["version"], m.get("hota_sub", -1) if m["version"] == HOTA else -1)
    d = semantic_upgrade(copy.deepcopy(m), src)
    d["version"], d["hota_sub"] = HOTA, TARGET_SUB
    c = UpgradeCodec(src, defaults)
    c.u32(d, "version")
    c.u32(d, "hota_sub")
    c.f = features_for(HOTA, TARGET_SUB)
    h3m_body(c, d)
    from . import decode
    out = decode(c.bytes())      # canonical form: exactly what a reader sees in the written file
    out["trailer"] = bytes(124)  # editors write 124 zero bytes; the game may leave garbage here
    return out, {"from": f"0x{m['version']:02x}/{m.get('hota_sub', -1)}", "filled": dict(c.filled),
                 "grown": dict(c.grown)}


# ------------------------------------------------------------------ build
def build(sources):
    """sources: iterable of raw (uncompressed) sub-9 map bytes."""
    rec = collections.defaultdict(collections.Counter)
    n = 0
    for raw in sources:
        RecordCodec(raw, rec).f = None
        c = RecordCodec(raw, rec)
        d = {}
        version = c.u32(d, "version")
        sub = c.u32(d, "hota_sub") if version == HOTA else -1
        if (version, sub) != (HOTA, TARGET_SUB):
            continue
        c.f = features_for(version, sub)
        h3m_body(c, d)
        n += 1
    return n, {k: v.most_common(1)[0][0] for k, v in rec.items()}


def _sources():
    import gzip
    import hashlib
    import zipfile
    from . import load_bytes
    root = Path(__file__).resolve().parents[2]
    maps = root / "GOG Galaxy" / "Games" / "HoMM 3 Complete" / "Maps"
    splits = Path(__file__).resolve().parents[1] / "splits"
    names = []
    for s in ("classic_train", "classic_val"):
        names += [x for x in (splits / f"{s}.txt").read_text(encoding="utf-8").split("\n") if x]
    classic_md5 = {hashlib.md5(load_bytes(f)).hexdigest() for f in maps.glob("*.h3m")}
    used = []
    for n in names:
        used.append(("classic:" + n, load_bytes(maps / n)))
    zroot = Path.home() / "OneDrive" / "Documents" / "My Games" / "vcmi" / "Mods" / "hota" / "mods" / "maps" / "Mods"
    for z in ("famousMaps", "officialMaps"):
        zp = zroot / z / "content.zip"
        if not zp.exists():
            continue
        zf = zipfile.ZipFile(zp)
        for n in zf.namelist():
            if n.lower().endswith(".h3m"):
                raw = zf.read(n)
                raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
                if hashlib.md5(raw).hexdigest() not in classic_md5:
                    used.append((f"hota-mod:{z}/{n}", raw))
    return used


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--build", action="store_true")
    a = ap.parse_args()
    if a.build:
        src = _sources()
        n, defaults = build(raw for _, raw in src)
        DEFAULTS_PATH.write_text(json.dumps({"maps": n, "sources": [s for s, _ in src], "defaults": defaults},
                                            indent=0), encoding="utf-8")
        print(f"{len(defaults)} field defaults from {n} sub-9 maps -> {DEFAULTS_PATH}")


if __name__ == "__main__":
    main()
