"""Read and write Heroes III .h3m maps (RoE, AB, SoD, HotA subrevisions 0-10).

    from h3m import read_map, write_map
    m = read_map("map.h3m")          # dict
    write_map(m, "copy.h3m")         # gzip, HotA editor compatible

The layout is described once (format.py / objects.py) through a bidirectional
codec, so write_map(read_map(x)) reproduces x byte for byte (after gunzip).
"""
import gzip
from pathlib import Path

from .codec import Codec, FormatError
from .features import features_for, HOTA, FORMAT_NAMES, MAP_SIZES
from .format import h3m_body

__all__ = ["read_map", "write_map", "decode", "encode", "FormatError", "MAP_SIZES"]


def decode(raw: bytes) -> dict:
    """Parse uncompressed .h3m bytes into a dict."""
    c = Codec(raw)
    d = {}
    version = c.u32(d, "version")
    sub = c.u32(d, "hota_sub") if version == HOTA else -1
    c.f = features_for(version, sub)
    h3m_body(c, d)
    return d


def encode(d: dict) -> bytes:
    """Serialise a map dict to uncompressed .h3m bytes."""
    c = Codec()
    c.u32(d, "version")
    sub = c.u32(d, "hota_sub") if d["version"] == HOTA else -1
    c.f = features_for(d["version"], sub)
    h3m_body(c, d)
    return c.bytes()


def load_bytes(path) -> bytes:
    data = Path(path).read_bytes()
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data


def read_map(path) -> dict:
    return decode(load_bytes(path))


def write_map(d: dict, path) -> None:
    Path(path).write_bytes(gzip.compress(encode(d), compresslevel=9))
