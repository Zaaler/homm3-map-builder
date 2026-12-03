"""Automated map load check through the VCMI map editor (VCMI 1.7.5 + hota mod).

    python tools/vcmi_load.py path/to/map.h3m [--timeout 60] [--show-log]

Launches VCMI_mapeditor.exe with the map, waits until the editor log shows the map
was loaded (or an error), then closes the editor. Prints a JSON verdict:
    {"map": ..., "loaded": true/false, "errors": [...], "warnings": [...], "seconds": ...}
Exit code 0 when the map loaded without error-level log lines.

The GUI window appears briefly; nothing in the game or VCMI install is modified.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

VCMI_DIR = Path(r"C:\Program Files\VCMI")
LOG = Path.home() / "OneDrive" / "Documents" / "My Games" / "vcmi" / "logs" / "VCMI_Editor_log.txt"
if not LOG.parent.exists():
    LOG = Path.home() / "Documents" / "My Games" / "vcmi" / "logs" / "VCMI_Editor_log.txt"

# patterns, tuned in branch B3 (see brain/HISTORY.md)
LOADED_PAT = re.compile(r"Making object rects")
ERROR_PAT = re.compile(r"\] (ERROR|CRITICAL) ")
WARN_PAT = re.compile(r"\] WARN ")
# error lines the editor also prints for untouched reference maps (calibrated on 12 refs, H6)
BENIGN = (
    "animation - Animation  failed to load",
    "Unable to find localization for string ''",
    "Unable to find localization for string 'faction.core.random.name'",
)


def is_benign(line: str) -> bool:
    return any(b in line for b in BENIGN)


def run(map_path: Path, timeout: float, settle: float = 4.0):
    start_size = LOG.stat().st_size if LOG.exists() else 0
    t0 = time.time()
    proc = subprocess.Popen([str(VCMI_DIR / "VCMI_mapeditor.exe"), str(map_path)], cwd=str(VCMI_DIR),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    seen_load_at = None
    text = ""
    try:
        while time.time() - t0 < timeout:
            time.sleep(1.0)
            if LOG.exists():
                with open(LOG, encoding="utf-8", errors="replace") as fh:
                    if LOG.stat().st_size < start_size:  # log was recreated
                        start_size = 0
                    fh.seek(start_size)
                    text = fh.read()
            if seen_load_at is None and LOADED_PAT.search(text):
                seen_load_at = time.time()
            if seen_load_at and time.time() - seen_load_at > settle:
                break
            if proc.poll() is not None:
                break
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    lines = text.splitlines()
    errors = [l for l in lines if ERROR_PAT.search(l) and not is_benign(l)]
    warnings = [l for l in lines if WARN_PAT.search(l)]
    return {
        "map": str(map_path),
        "loaded": seen_load_at is not None and not errors,
        "load_marker_seen": seen_load_at is not None,
        "errors": errors[:20],
        "warnings": warnings[:20],
        "seconds": round(time.time() - t0, 1),
    }, lines


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("maps", nargs="+")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--show-log", action="store_true")
    a = ap.parse_args(argv)
    ok = True
    for m in a.maps:
        verdict, lines = run(Path(m).resolve(), a.timeout)
        if a.show_log:
            print("\n".join(l for l in lines if "TRACE" not in l)[-6000:])
        print(json.dumps(verdict, indent=1))
        ok &= verdict["loaded"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
