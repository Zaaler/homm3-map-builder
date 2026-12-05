"""Load check for .h3m files (task "Load checking"), the level each file reaches.

    python tools/load_check.py out/*.h3m [--jobs 6] [--json report.json]

L1  strict re-parse with our reader: the file decodes, re-encodes to the identical bytes, and the
    trailer after the last section is all zero. Always required.
L2  VCMI 1.7.5 (+ HotA mod) loads it headless: CMapService::loadMap on the file bytes inside the
    installed VCMI_lib.dll (tools/vcmi_rmg.py). Kept because VCMI loads the genuine HotA 1.8 random
    maps (H8). Run in worker processes; a crash fails only that file.
L3  HotA 1.8.0 itself: not automated (branch B2 closed). Files are "not yet opened in HotA";
    manual check: open each file in h3hota_maped.exe (File > Open) or start it in the game.

`level` = highest level passed with all lower levels passed (0 = L1 failed).
"""
import argparse
import json
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))


def strict_reparse(raw: bytes):
    """L1. Returns (ok, error)."""
    import gzip
    from h3m import decode, encode
    try:
        data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        m = decode(data)
        if any(m.get("trailer", b"")):
            return False, "non-zero bytes after the last section"
        if encode(m) != data:
            return False, "re-encode differs from the file"
        return True, None
    except Exception as e:  # noqa: BLE001 - any parse failure is a rejection
        return False, f"{type(e).__name__}: {e}"


def _worker():
    """Reads file paths on stdin, prints one JSON verdict per file (L2)."""
    sys.path.insert(0, str(HERE.parent))
    from vcmi_rmg import Vcmi
    vc = Vcmi()
    for line in sys.stdin:
        p = line.strip()
        if not p:
            continue
        try:
            cmap = vc.load_map(Path(p).read_bytes(), name=Path(p).stem)
            vc.free_map(cmap)
            print(json.dumps({"path": p, "L2": True}), flush=True)
        except OSError:
            print(json.dumps({"path": p, "L2": False, "error": vc.last_error or "crash"}), flush=True)
            return 3   # restart: library state after a C++ exception is not trusted


def vcmi_check(paths, jobs=4):
    """L2 for many files. Returns {path: (ok, error)}."""
    out, lock = {}, threading.Lock()
    chunks = [paths[i::jobs] for i in range(jobs)]

    def run(todo):
        while todo:
            p = subprocess.Popen([sys.executable, str(HERE), "--worker"], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            # feed stdin from a thread: writing everything before reading stdout deadlocks once
            # the worker's stdout pipe fills (both sides block)
            def feed(pp=p, items=list(todo)):
                try:
                    pp.stdin.write("\n".join(items) + "\n")
                    pp.stdin.close()
                except OSError:
                    pass
            threading.Thread(target=feed, daemon=True).start()
            seen = set()
            for line in p.stdout:
                if line.startswith("{"):
                    r = json.loads(line)
                    seen.add(r["path"])
                    with lock:
                        out[r["path"]] = (r["L2"], r.get("error"))
            p.wait()
            todo = [t for t in todo if t not in seen]
            if todo and p.returncode not in (0, 3):   # hard crash on todo[0]
                with lock:
                    out[todo[0]] = (False, f"VCMI crashed (exit {p.returncode})")
                todo = todo[1:]

    ts = [threading.Thread(target=run, args=(c,)) for c in chunks if c]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return out


def check(paths, jobs=4, vcmi=True):
    paths = [str(Path(p).resolve()) for p in paths]
    res = {}
    for p in paths:
        ok, err = strict_reparse(Path(p).read_bytes())
        res[p] = {"L1": ok, "L1_error": err, "L2": None, "L2_error": None, "L3": "not yet opened in HotA"}
    if vcmi:
        todo = [p for p in paths if res[p]["L1"]]
        for p, (ok, err) in vcmi_check(todo, jobs).items():
            res[p]["L2"], res[p]["L2_error"] = ok, err
    for r in res.values():
        r["level"] = 0 if not r["L1"] else (2 if r["L2"] else 1)
    return res


def main():
    if "--worker" in sys.argv:
        sys.exit(_worker() or 0)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--no-vcmi", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    res = check(a.files, a.jobs, not a.no_vcmi)
    for p, r in res.items():
        err = r["L1_error"] or r["L2_error"] or ""
        print(f"L{r['level']}  {Path(p).name}  {err}")
    n = len(res)
    print(f"{n} files: L1 {sum(r['L1'] for r in res.values())}, L2 {sum(bool(r['L2']) for r in res.values())}; "
          "L3 not automated (open in h3hota_maped.exe to check)")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1), encoding="utf-8")
    sys.exit(0 if all(r["level"] >= (2 if not a.no_vcmi else 1) for r in res.values()) else 1)


if __name__ == "__main__":
    main()
