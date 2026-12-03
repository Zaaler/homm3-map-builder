"""Bidirectional binary codec.

Every section of the .h3m format is described once as a function ``fn(c, d)`` where
``c`` is a Codec and ``d`` a dict. In read mode the codec fills ``d`` from bytes; in
write mode it serialises ``d`` back to bytes. One description therefore gives both a
reader and a writer, and round-trips are exact by construction.
"""
import struct


class FormatError(Exception):
    pass


_FMT = {"u8": "<B", "i8": "<b", "u16": "<H", "i16": "<h", "u32": "<I", "i32": "<i"}


class Codec:
    def __init__(self, data: bytes | None = None, features=None):
        self.reading = data is not None
        self.buf = data if self.reading else bytearray()
        self.pos = 0
        self.f = features

    # ---- primitives -------------------------------------------------------
    def _num(self, kind, d, k):
        fmt = _FMT[kind]
        size = struct.calcsize(fmt)
        if self.reading:
            if self.pos + size > len(self.buf):
                raise FormatError(f"unexpected end of data at {self.pos} reading {k}")
            v = struct.unpack_from(fmt, self.buf, self.pos)[0]
            self.pos += size
            d[k] = v
            return v
        v = d[k]
        self.buf += struct.pack(fmt, v)
        return v

    def u8(self, d, k):
        return self._num("u8", d, k)

    def i8(self, d, k):
        return self._num("i8", d, k)

    def u16(self, d, k):
        return self._num("u16", d, k)

    def i16(self, d, k):
        return self._num("i16", d, k)

    def u32(self, d, k):
        return self._num("u32", d, k)

    def i32(self, d, k):
        return self._num("i32", d, k)

    def bool(self, d, k):
        """Bools are kept as their raw byte so non-0/1 values survive a round-trip."""
        return self._num("u8", d, k) != 0

    def raw(self, d, k, n):
        """Fixed-size raw bytes (bitmasks, padding)."""
        if self.reading:
            if self.pos + n > len(self.buf):
                raise FormatError(f"unexpected end of data at {self.pos} reading {k}")
            v = bytes(self.buf[self.pos:self.pos + n])
            self.pos += n
            d[k] = v
            return v
        v = d[k]
        if len(v) != n:
            raise FormatError(f"{k}: expected {n} bytes, got {len(v)}")
        self.buf += v
        return v

    def string(self, d, k):
        """u32 length + bytes. Text is decoded as latin-1 so every byte round-trips;
        use ``text()`` to get a display string in the map's real code page."""
        if self.reading:
            n = struct.unpack_from("<I", self.buf, self.pos)[0]
            if n > 500_000:
                raise FormatError(f"implausible string length {n} at {self.pos} ({k})")
            self.pos += 4
            if self.pos + n > len(self.buf):
                raise FormatError(f"unexpected end of data at {self.pos} reading string {k}")
            d[k] = bytes(self.buf[self.pos:self.pos + n]).decode("latin-1")
            self.pos += n
            return d[k]
        b = d[k].encode("latin-1")
        self.buf += struct.pack("<I", len(b)) + b
        return d[k]

    def pos3(self, d, k):
        if self.reading:
            d[k] = tuple(self.buf[self.pos:self.pos + 3])
            if len(d[k]) != 3:
                raise FormatError(f"unexpected end of data at {self.pos} reading {k}")
            self.pos += 3
            return d[k]
        self.buf += bytes(d[k])
        return d[k]

    # ---- structure helpers ------------------------------------------------
    def sub(self, d, k, fn, *args):
        """Nested dict section."""
        if self.reading:
            d[k] = {}
        fn(self, d[k], *args)
        return d[k]

    def items(self, d, k, count, fn, *args):
        """List of ``count`` sub-dicts (count already known)."""
        if self.reading:
            d[k] = [{} for _ in range(count)]
        elif len(d[k]) != count:
            raise FormatError(f"{k}: expected {count} items, got {len(d[k])}")
        for i, item in enumerate(d[k]):
            fn(self, item, *args)
        return d[k]

    def counted(self, d, k, width, fn, *args):
        """Length-prefixed list. In write mode the prefix is taken from len(list)."""
        ck = k + "#"
        if not self.reading:
            d[ck] = len(d[k])
        n = getattr(self, width)(d, ck)
        return self.items(d, k, n, fn, *args)

    def remaining(self):
        return len(self.buf) - self.pos

    def bytes(self) -> bytes:
        return bytes(self.buf)


def text(s: str, codepage: str = "cp1251") -> str:
    """Display form of a map string stored by the codec."""
    try:
        return s.encode("latin-1").decode(codepage)
    except UnicodeDecodeError:
        return s
