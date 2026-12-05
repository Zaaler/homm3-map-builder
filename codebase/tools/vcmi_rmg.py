"""Headless VCMI random map generator: calls the RMG inside the installed VCMI_lib.dll.

    python tools/vcmi_rmg.py --out ../output/vcmi_rmg/batch1 --n 5 --size 72 --seed 1000
    python tools/vcmi_rmg.py --list-templates [--size 72 --levels 2]

No compiler or VCMI build is needed. The script loads VCMI 1.7.5's own `VCMI_lib.dll` with
ctypes, starts the library the same way the map editor does (GameLibrary ->
initializeFilesystem -> initializeLibrary, which loads the enabled mods such as hota and their
RMG templates), then for every map builds a `CMapGenOptions`, runs
`CMapGenerator(options, EditorCallback(nullptr), seed).generate()` and writes the result with
`CMapService::saveMap` as a `.vmap` (VCMI's zip-of-JSON format; the library cannot write .h3m).
Read them with `h3m.vmap.read_vmap`. Background and caveats: docs/vcmi_rmg.md.

The functions are called by their exported (MSVC-mangled) names, so this is tied to the exact
DLL build: it checks the VCMI version string in VCMI_lib.dll and refuses to run on another one.
Objects are allocated in oversized buffers (we do not know sizeof() of VCMI classes) and std::string
/ boost::filesystem::path arguments are laid out by hand in the MSVC x64 release layout.

A C++ exception inside the generator (e.g. "no template fits these options") surfaces as an
OSError with code 0xe06d7363; the map is skipped and reported. Each worker process restarts
after a failure because the library state after an aborted generation is not trusted.

Settings that are not given are left random, as in the game's random map dialog (template,
player count, water, monster strength). Output per map: `<prefix>_<seed>.vmap` plus one line in
`manifest.jsonl` with the settings and the seed.
"""
import argparse
import ctypes as C
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

VCMI_DIR = Path(r"C:\Program Files\VCMI")
EXPECTED_VERSION = b"1.7.5"

RANDOM_SIZE = -1
WATER = {"random": -1, "none": 0, "normal": 1, "islands": 2}
MONSTERS = {"random": -2, "weak": 2, "normal": 3, "strong": 4}

BIG = 1 << 20  # bytes reserved per C++ object of unknown size


class Vcmi:
    def __init__(self, vcmi_dir: Path = VCMI_DIR, log: bool = False):
        self.dir = vcmi_dir
        data = (vcmi_dir / "VCMI_lib.dll").read_bytes()
        if b"VCMI " + EXPECTED_VERSION not in data and EXPECTED_VERSION not in data:
            raise RuntimeError(f"VCMI_lib.dll is not version {EXPECTED_VERSION.decode()}; mangled-name calls may not match")
        os.add_dll_directory(str(vcmi_dir))
        os.chdir(vcmi_dir)  # VCMI's data path on Windows is "." (lib/VCMIDirs.cpp)
        self.crt = C.CDLL("ucrtbase")
        self.crt.malloc.restype = C.c_void_p
        self.crt.malloc.argtypes = [C.c_size_t]
        self.crt.free.argtypes = [C.c_void_p]
        self.lib = C.CDLL(str(vcmi_dir / "VCMI_lib.dll"))
        self._install_exception_peek()
        self._init_library(log)

    def _install_exception_peek(self):
        """Vectored handler that records what() of thrown MSVC C++ exceptions (0xE06D7363) so a
        failure can be reported with its message. It only reads; the search continues normally."""
        self.last_error = None
        HANDLER = C.WINFUNCTYPE(C.c_long, C.c_void_p)

        def peek(pointers):
            try:
                rec = C.c_void_p.from_address(pointers).value
                if C.c_uint32.from_address(rec).value == 0xE06D7363:
                    obj = C.c_void_p.from_address(rec + 32 + 8).value
                    what = C.c_void_p.from_address(obj + 8).value  # std::exception::_Data._What
                    if not what:  # class overrides what(): call it (vtable slot 1)
                        vt = C.c_void_p.from_address(obj).value
                        what = C.CFUNCTYPE(C.c_void_p, C.c_void_p)(C.c_void_p.from_address(vt + 8).value)(obj)
                    self.last_error = C.string_at(what).decode("utf-8", "replace") if what else "?"
            except Exception:
                pass
            return 0  # EXCEPTION_CONTINUE_SEARCH

        self._peek = HANDLER(peek)
        k32 = C.WinDLL("kernel32")
        k32.AddVectoredExceptionHandler.restype = C.c_void_p
        k32.AddVectoredExceptionHandler.argtypes = [C.c_ulong, C.c_void_p]
        k32.AddVectoredExceptionHandler(1, C.cast(self._peek, C.c_void_p))

    # --- low level helpers -------------------------------------------------
    def fn(self, name, restype=None, *argtypes):
        f = self.lib[name]
        f.restype = restype
        f.argtypes = list(argtypes)
        return f

    def alloc(self, size=BIG):
        p = self.crt.malloc(size)
        C.memset(p, 0, size)
        return p

    def std_string(self, s: str):
        """MSVC std::string for a const& argument (caller keeps ownership)."""
        b = s.encode("utf-8")
        buf = (C.c_char * 32)()
        keep = None
        if len(b) <= 15:
            C.memmove(buf, b, len(b))
            cap = 15
        else:
            keep = C.create_string_buffer(b, len(b) + 1)
            C.c_void_p.from_buffer(buf).value = C.addressof(keep)
            cap = len(b)
        C.c_size_t.from_buffer(buf, 16).value = len(b)
        C.c_size_t.from_buffer(buf, 24).value = cap
        return buf, keep

    @staticmethod
    def read_std_string(addr: int) -> str:
        size = C.c_size_t.from_address(addr + 16).value
        cap = C.c_size_t.from_address(addr + 24).value
        data = C.c_void_p.from_address(addr).value if cap > 15 else addr
        return C.string_at(data, size).decode("utf-8", "replace")

    def bfs_path(self, p: str):
        """boost::filesystem::path passed BY VALUE: the callee destroys it, so the wide buffer
        is heap-allocated with the shared UCRT malloc (MSVC operator delete -> free)."""
        w = p.encode("utf-16-le")
        n = len(w) // 2
        obj = self.alloc(32)
        if n <= 7:
            C.memmove(obj, w, len(w))
            cap = 7
        else:
            heap = self.alloc(len(w) + 2)
            C.memmove(heap, w, len(w))
            C.c_void_p.from_address(obj).value = heap
            cap = n
        C.c_size_t.from_address(obj + 16).value = n
        C.c_size_t.from_address(obj + 24).value = cap
        return obj

    # --- library start-up (mirrors mapeditor/mainwindow.cpp) ----------------
    def _init_library(self, log):
        t0 = time.time()
        gl = self.alloc()
        self.fn("??0GameLibrary@@QEAA@XZ", C.c_void_p, C.c_void_p)(gl)
        C.c_void_p.in_dll(self.lib, "?LIBRARY@@3PEAVGameLibrary@@EA").value = gl
        self.fn("?initializeFilesystem@GameLibrary@@QEAAX_N@Z", None, C.c_void_p, C.c_bool)(gl, False)
        self.fn("?initializeLibrary@GameLibrary@@QEAAXXZ", None, C.c_void_p)(gl)
        self.gamelib = gl
        self.init_seconds = time.time() - t0

        P = C.c_void_p
        self._opt_ctor = self.fn("??0CMapGenOptions@@QEAA@XZ", P, P)
        self._opt_dtor = self.fn("??1CMapGenOptions@@UEAA@XZ", None, P)
        self._set_w = self.fn("?setWidth@CMapGenOptions@@QEAAXH@Z", None, P, C.c_int)
        self._set_h = self.fn("?setHeight@CMapGenOptions@@QEAAXH@Z", None, P, C.c_int)
        self._set_lv = self.fn("?setLevels@CMapGenOptions@@QEAAXH@Z", None, P, C.c_int)
        self._set_players = self.fn("?setHumanOrCpuPlayerCount@CMapGenOptions@@QEAAXC@Z", None, P, C.c_int8)
        self._set_comp = self.fn("?setCompOnlyPlayerCount@CMapGenOptions@@QEAAXC@Z", None, P, C.c_int8)
        self._set_teams = self.fn("?setTeamCount@CMapGenOptions@@QEAAXC@Z", None, P, C.c_int8)
        self._set_water = self.fn("?setWaterContent@CMapGenOptions@@QEAAXW4EWaterContent@2@@Z", None, P, C.c_int)
        self._set_monster = self.fn("?setMonsterStrength@CMapGenOptions@@QEAAXW4EMonsterStrength@2@@Z", None, P, C.c_int)
        self._set_road = self.fn("?setRoadEnabled@CMapGenOptions@@QEAAXAEBVRoadId@@_N@Z", None, P, P, C.c_bool)
        self._set_tpl = self.fn("?setMapTemplate@CMapGenOptions@@QEAAXAEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@@Z", None, P, P)
        self._get_tpl = self.fn("?getMapTemplate@CMapGenOptions@@QEBAPEBVCRmgTemplate@@XZ", P, P)
        self._possible = self.fn("?getPossibleTemplates@CMapGenOptions@@QEBA?AV?$vector@PEBVCRmgTemplate@@V?$allocator@PEBVCRmgTemplate@@@std@@@std@@XZ", P, P, P)
        self._tpl_name = self.fn("?getName@CRmgTemplate@@QEBAAEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@XZ", P, P)
        self._tpl_id = self.fn("?getId@CRmgTemplate@@QEBAAEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@XZ", P, P)
        self._cb_ctor = self.fn("??0EditorCallback@@QEAA@PEBVCMap@@@Z", P, P, P)
        self._cb_setmap = self.fn("?setMap@EditorCallback@@QEAAXPEBVCMap@@@Z", None, P, P)
        self._gen_ctor = self.fn("??0CMapGenerator@@QEAA@AEAVCMapGenOptions@@PEAVIGameInfoCallback@@H@Z", P, P, P, P, C.c_int)
        self._gen_dtor = self.fn("??1CMapGenerator@@UEAA@XZ", None, P)
        self._gen_config = self.fn("?getConfig@CMapGenerator@@QEBAAEBUConfig@1@XZ", P, P)
        self._generate = self.fn("?generate@CMapGenerator@@QEAA?AV?$unique_ptr@VCMap@@U?$default_delete@VCMap@@@std@@@std@@XZ", P, P, P)
        self._svc_ctor = self.fn("??0CMapService@@QEAA@XZ", P, P)
        self._save = self.fn("?saveMap@CMapService@@UEBAXAEBV?$unique_ptr@VCMap@@U?$default_delete@VCMap@@@std@@@std@@Vpath@filesystem@boost@@@Z", None, P, P, P)

        text = (self.dir / "config" / "randomMap.json").read_text(encoding="utf-8")
        val = lambda key: re.search(rf'"{key}"\s*:\s*("?)([\w]+)\1', text).group(2)  # noqa: E731 (VCMI JSON is lax)
        self.cfg_expect = (int(val("minGuardStrength")), int(val("treasureValueLimit")),
                           int(val("seerHutValue")), val("defaultRoadType"))
        self.cb = self.alloc()
        self._cb_ctor(self.cb, None)
        self.svc = self.alloc(4096)
        self._svc_ctor(self.svc)

    # --- object id table ------------------------------------------------------
    def _safe_qword(self, addr):
        k32 = C.WinDLL("kernel32")
        buf, n = C.c_uint64(), C.c_size_t()
        ok = k32.ReadProcessMemory(C.c_void_p(k32.GetCurrentProcess()), C.c_void_p(addr), C.byref(buf), 8, C.byref(n))
        return buf.value if ok else None

    def _find_object_handler(self):
        """LIBRARY->objtypeh: the GameLibrary member pointing at a CObjectClassesHandler
        (found by its exported vtable, so no member offset is hard-coded)."""
        vt = C.cast(self.lib["??_7CObjectClassesHandler@@6B@"], C.c_void_p).value
        for off in range(0, 4096, 8):
            p = C.c_void_p.from_address(self.gamelib + off).value
            if p and p % 8 == 0 and self._safe_qword(p) == vt:
                return p
        raise RuntimeError("CObjectClassesHandler not found in GameLibrary")

    @staticmethod
    def _set_ints(set_addr):
        """In-order values of an MSVC std::set<int-like> (node: left,parent,right,color,isnil,value@28)."""
        head = C.c_void_p.from_address(set_addr).value
        out = []

        def walk(n):
            while n and not C.c_bool.from_address(n + 25).value:
                walk(C.c_void_p.from_address(n).value)
                out.append(C.c_int32.from_address(n + 28).value)
                n = C.c_void_p.from_address(n + 16).value
        walk(C.c_void_p.from_address(head + 8).value)
        return out

    def object_ids(self):
        """[(id, subid, typeName, subTypeName)] for every object type VCMI knows (core + mods).
        id/subid are the .h3m object class/subclass numbers; the names are what .vmap files use."""
        P = C.c_void_p
        h = self._find_object_handler()
        known = self.fn("?knownObjects@CObjectClassesHandler@@QEBA?AV?$set@VMapObjectID@@U?$less@VMapObjectID@@@std@@V?$allocator@VMapObjectID@@@3@@std@@XZ", P, P, P)
        known_sub = self.fn("?knownSubObjects@CObjectClassesHandler@@QEBA?AV?$set@VMapObjectSubID@@U?$less@VMapObjectSubID@@@std@@V?$allocator@VMapObjectSubID@@@3@@std@@VMapObjectID@@@Z", P, P, P, C.c_int32)
        handler_for = self.fn("?getHandlerFor@CObjectClassesHandler@@QEBA?AV?$shared_ptr@VAObjectTypeHandler@@@std@@VMapObjectID@@VMapObjectSubID@@@Z", P, P, P, C.c_int32, C.c_int32)
        S = "?AV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@XZ"
        type_name = self.fn("?getTypeName@AObjectTypeHandler@@QEBA" + S, P, P, P)
        sub_name = self.fn("?getSubTypeName@AObjectTypeHandler@@QEBA" + S, P, P, P)
        out = []
        s = (C.c_char * 16)()
        known(h, C.addressof(s))
        for oid in self._set_ints(C.addressof(s)):
            ss = (C.c_char * 16)()
            try:
                known_sub(h, C.addressof(ss), oid)
            except OSError:
                continue
            for sub in self._set_ints(C.addressof(ss)):
                sp = (C.c_void_p * 2)()
                try:
                    handler_for(h, C.addressof(sp), oid, sub)
                except OSError:
                    continue
                if not sp[0]:
                    continue
                names = []
                for f in (type_name, sub_name):
                    st = (C.c_char * 32)()
                    f(sp[0], C.addressof(st))
                    names.append(self.read_std_string(C.addressof(st)))
                out.append((oid, sub, names[0], names[1]))
        return out

    # --- API -----------------------------------------------------------------
    def options(self, size=72, height=None, levels=1, players=RANDOM_SIZE, comp_players=RANDOM_SIZE,
                teams=RANDOM_SIZE, water="random", monsters="random", template=None, roads=(1, 2, 3)):
        """roads: enabled road types (1 dirt, 2 gravel, 3 cobblestone). CMapGenOptions starts
        with none, and then the RMG lays no roads at all; the editor's dialog enables all three
        by default, so we do too."""
        opt = self.alloc()
        self._opt_ctor(opt)
        for rid in roads:
            rid_obj = C.c_int32(rid)  # RoadId is an int wrapper passed by const&
            self._set_road(opt, C.addressof(rid_obj), True)
        self._set_w(opt, size)
        self._set_h(opt, height or size)
        self._set_lv(opt, levels)
        if players != RANDOM_SIZE:
            self._set_players(opt, players)
        if comp_players != RANDOM_SIZE:
            self._set_comp(opt, comp_players)
        if teams != RANDOM_SIZE:
            self._set_teams(opt, teams)
        self._set_water(opt, WATER[water])
        self._set_monster(opt, MONSTERS[monsters])
        if template:
            s, keep = self.std_string(template)
            self._set_tpl(opt, C.addressof(s))
            if not self._get_tpl(opt):
                raise ValueError(f"unknown template {template!r}")
        return opt

    def possible_templates(self, opt):
        vec = (C.c_void_p * 3)()
        self._possible(opt, C.addressof(vec))
        begin, end = vec[0], vec[1]
        out = []
        for i in range((end - begin) // 8 if begin else 0):
            t = C.c_void_p.from_address(begin + 8 * i).value
            out.append((self.read_std_string(self._tpl_id(t)), self.read_std_string(self._tpl_name(t))))
        return out

    def template_of(self, opt):
        t = self._get_tpl(opt)
        return self.read_std_string(self._tpl_name(t)) if t else None

    # CMapGenerator::Config (lib/rmg/CMapGenerator.h) in the MSVC x64 layout: offsets of fields
    # we check against config/randomMap.json before touching `singleThread`.
    CFG_MIN_GUARD, CFG_DEFAULT_ROAD, CFG_TREASURE_LIMIT, CFG_SEER_HUT, CFG_SINGLE_THREAD = 32, 40, 104, 280, 284

    def _force_single_thread(self, gen):
        """The RMG runs zone jobs on a thread pool unless `singleThread` is set, which makes the
        result depend on timing. Set it in this generator's config (VCMI's own deterministic
        path, normally enabled from randomMap.json) after verifying the layout."""
        cfg = self._gen_config(gen)
        rd = lambda off: C.c_int32.from_address(cfg + off).value  # noqa: E731
        road = self.read_std_string(cfg + self.CFG_DEFAULT_ROAD)
        if (rd(self.CFG_MIN_GUARD), rd(self.CFG_TREASURE_LIMIT), rd(self.CFG_SEER_HUT), road) != self.cfg_expect:
            raise RuntimeError("CMapGenerator::Config layout does not match; cannot force single thread")
        C.c_bool.from_address(cfg + self.CFG_SINGLE_THREAD).value = True

    def generate(self, opt, seed: int, deterministic: bool = True):
        """Returns an owned CMap* (as int)."""
        gen = self.alloc()
        self._gen_ctor(gen, opt, self.cb, seed)
        if deterministic:
            self._force_single_thread(gen)
        ret = (C.c_void_p * 1)()
        try:
            self._generate(gen, C.addressof(ret))
        finally:
            self._gen_dtor(gen)
            self.crt.free(gen)
        return ret[0]

    def load_map(self, raw: bytes, name: str = "check", encoding: str = "CP1252") -> int:
        """Load a map from file bytes (.h3m, gzipped or not) with VCMI's own loader, headless.
        Returns an owned CMap* (free with free_map); raises OSError (message in self.last_error)
        when VCMI rejects the map."""
        if not hasattr(self, "_load_buf"):
            self._load_buf = self.fn(
                "?loadMap@CMapService@@UEBA?AV?$unique_ptr@VCMap@@U?$default_delete@VCMap@@@std@@@std@@"
                "PEBEHAEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@3@11PEAVIGameInfoCallback@@@Z",
                C.c_void_p, C.c_void_p, C.c_void_p, C.c_char_p, C.c_int, *[C.c_void_p] * 4)
        buf = C.create_string_buffer(raw, len(raw))
        strs = [self.std_string(s) for s in (name, "core", encoding)]
        ret = (C.c_void_p * 1)()
        self.last_error = None
        self._load_buf(self.svc, C.addressof(ret), buf, len(raw), *[C.addressof(s[0]) for s in strs], self.cb)
        return ret[0]

    def save(self, cmap: int, path: Path):
        holder = (C.c_void_p * 1)(cmap)  # std::unique_ptr<CMap> is a bare pointer
        self._cb_setmap(self.cb, cmap)  # the editor does this in MapController::setMap
        self._save(self.svc, C.addressof(holder), self.bfs_path(str(path)))

    def free_map(self, cmap: int):
        vtbl = C.c_void_p.from_address(cmap).value
        deleting_dtor = C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_uint)(C.c_void_p.from_address(vtbl).value)
        self._cb_setmap(self.cb, None)
        deleting_dtor(cmap, 1)


def parse_levels(v):
    return v if v == "random" else int(v)


def worker(args):
    """Generates the seeds in args.seeds (a list) into args.out; writes manifest lines to stdout."""
    import random
    vc = Vcmi()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for seed in args.seeds:
        rng = random.Random(seed)
        levels = rng.choice([1, 2]) if args.levels == "random" else args.levels
        size = rng.choice([36, 72, 108, 144]) if args.size == 0 else args.size
        rec = {"seed": seed, "size": size, "levels": levels, "players": args.players,
               "water": args.water, "monsters": args.monsters, "template_req": args.template}
        t0 = time.time()
        try:
            opt = vc.options(size=size, levels=levels, players=args.players, water=args.water,
                             monsters=args.monsters, template=args.template)
            cmap = vc.generate(opt, seed, deterministic=not args.threaded)
            rec["template"] = vc.template_of(opt)
            path = out / f"{args.prefix}_{seed}.vmap"
            vc.save(cmap, path)
            vc.free_map(cmap)
            rec.update(ok=True, file=path.name, seconds=round(time.time() - t0, 2))
        except (OSError, ValueError, RuntimeError) as e:
            msg = vc.last_error if isinstance(e, OSError) and vc.last_error else str(e)
            rec.update(ok=False, error=msg, stage="save" if "template" in rec else "generate",
                       seconds=round(time.time() - t0, 2))
            print(json.dumps(rec), flush=True)
            return 3  # restart the worker after a failed generation
        print(json.dumps(rec), flush=True)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="../output/vcmi_rmg/batch")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1, help="first seed; map i uses seed+i")
    ap.add_argument("--size", type=int, default=72, help="36/72/108/144 (or any); 0 = random per map")
    ap.add_argument("--levels", type=parse_levels, default=1, help="1, 2 or random")
    ap.add_argument("--players", type=int, default=RANDOM_SIZE, help="human-or-CPU players, -1 = random")
    ap.add_argument("--water", choices=list(WATER), default="random")
    ap.add_argument("--monsters", choices=list(MONSTERS), default="random")
    ap.add_argument("--template", default=None, help="template name (see --list-templates); default random")
    ap.add_argument("--prefix", default="rmg")
    ap.add_argument("--list-templates", action="store_true")
    ap.add_argument("--jobs", type=int, default=1, help="parallel worker processes")
    ap.add_argument("--threaded", action="store_true",
                    help="keep VCMI's thread pool (faster per map)")
    ap.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.worker is not None:
        text = sys.stdin.read() if args.worker == "-" else args.worker
        args.seeds = [int(s) for s in text.split(",") if s.strip()]
        sys.exit(worker(args))

    if args.list_templates:
        vc = Vcmi()
        opt = vc.options(size=args.size or 72, levels=1 if args.levels == "random" else args.levels,
                         players=args.players)
        for tid, name in vc.possible_templates(opt):
            print(f"{name}\t({tid})")
        print(f"# library init {vc.init_seconds:.1f}s", file=sys.stderr)
        return

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(args.seed, args.seed + args.n))
    base = [sys.executable, str(Path(__file__).resolve()), "--out", str(out), "--size", str(args.size),
            "--levels", str(args.levels), "--players", str(args.players), "--water", args.water,
            "--monsters", args.monsters, "--prefix", args.prefix, "--worker", "-"]
    if args.template:
        base += ["--template", args.template]
    if args.threaded:
        base += ["--threaded"]
    manifest = open(out / "manifest.jsonl", "a", encoding="utf-8")
    lock = threading.Lock()
    stats = {"ok": 0, "fail": 0}

    def record(rec):
        with lock:
            manifest.write(json.dumps(rec) + "\n")
            manifest.flush()
            stats["ok" if rec["ok"] else "fail"] += 1
            msg = ("OK  " if rec["ok"] else "FAIL") + f" seed {rec['seed']} {rec.get('template')} " \
                f"{rec.get('size')}x{rec.get('levels')} {rec.get('seconds')}s {rec.get('error', '')}"
            print(msg.encode("ascii", "replace").decode(), flush=True)

    def run_chunk(todo):
        while todo:
            proc = subprocess.Popen(base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            proc.stdin.write(",".join(map(str, todo)))
            proc.stdin.close()
            done = set()
            for line in proc.stdout:
                if line.startswith("{"):
                    rec = json.loads(line)
                    done.add(rec["seed"])
                    record(rec)
            proc.wait()
            todo = [s for s in todo if s not in done]
            if proc.returncode not in (0, 3) and todo:  # hard crash: the unfinished seed is the culprit
                record({"seed": todo[0], "ok": False, "error": f"worker crashed (exit {proc.returncode})"})
                todo = todo[1:]

    t0 = time.time()
    chunks = [seeds[i::args.jobs] for i in range(args.jobs)]
    threads = [threading.Thread(target=run_chunk, args=(c,)) for c in chunks if c]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(f"done: {stats['ok']} ok, {stats['fail']} failed in {time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    main()
