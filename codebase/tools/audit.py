"""Phase 0 audit (task 0.6): writes `reports/phase0_audit.md` and `reports/phase0_audit.json`.

    python tools/audit.py [--jobs 6] [--vcmi-sample 5000]

Sources:
  * classic: the 334 maps shipped with the game. This reads headers and object lists only, for
    descriptive counts. Model-relevant statistics (vocabulary coverage) use train+val only.
  * hota: the 4 HotA 1.8 random maps.
  * vcmi: 49,991 VCMI random maps. Header counts come from the RMG manifest. Exact duplicates use
    the layers of all maps. Factions, vocabulary and collisions use the encoded records
    (`<D>/ds/vcmi`, sample).
Gate inputs are read from the check reports: `reports/phase0_roundtrip.json`,
`reports/phase0_retile.json`, `reports/phase0_zones.json` and `reports/phase0_sizes.json`.
"""
import argparse
import collections
import glob
import hashlib
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
ROOT = HERE.parents[2]
GAME = ROOT / "GOG Galaxy" / "Games" / "HoMM 3 Complete"
DATA = Path.home() / "homm3-data"
SPLITS = HERE.parents[1] / "splits"
REP = ROOT / "reports"

FACTIONS = ["Castle", "Rampart", "Tower", "Inferno", "Necropolis", "Dungeon", "Stronghold", "Fortress",
            "Conflux", "Cove", "Factory", "Bulwark"]
TERRAINS = ["Dirt", "Sand", "Grass", "Snow", "Swamp", "Rough", "Subterranean", "Lava", "Water", "Rock",
            "Highlands", "Wasteland"]
VICTORY = {-1: "standard", 0: "acquire artifact", 1: "accumulate creatures", 2: "accumulate resources",
           3: "upgrade town", 4: "build grail", 5: "defeat hero", 6: "capture town", 7: "defeat monster",
           8: "flag dwellings", 9: "flag mines", 10: "transport artifact", 11: "eliminate monsters",
           12: "survive time"}
LOSS = {-1: "standard", 0: "lose town", 1: "lose hero", 2: "time expires"}
TOWN, RTOWN, HERO, RHERO, PLACEHOLDER = 98, 77, 34, 70, 214
SEER, QGUARD, EVENT, PANDORA = 83, 215, 26, 6
MONSTERS = {54, 71, 72, 73, 74, 75, 162, 163, 164}
HOTA_ONLY_TERRAIN = {10, 11}
HOTA_ONLY_FACTION = {9, 10, 11}


def split(name):
    return [x for x in (SPLITS / f"{name}.txt").read_text(encoding="utf-8").split("\n") if x]


def _payload(o, keys):
    for k in keys:
        v = o.get(k)
        if isinstance(v, (list, bytes, dict)) and len(v) and any(v if not isinstance(v, dict) else v.values()):
            return True
        if isinstance(v, int) and v not in (0, -1):
            return True
    return False


def scan_h3m(path):
    """Header/object statistics of one .h3m map (no upgrade: the original revision)."""
    from h3m import read_map
    try:
        raw = Path(path).read_bytes()
        m = read_map(path)
    except Exception as e:  # noqa: BLE001
        return {"path": str(path), "error": f"{type(e).__name__}: {e}"}
    h = m["header"]
    tpls = m["templates"]
    S, L = h["size"], 2 if h["underground"] else 1
    tiles = np.frombuffer(bytes(m["terrain"]["tiles"]), np.uint8)[: L * S * S * 7].reshape(L, S, S, 7)
    ter = tiles[..., 0]
    land = ter != 9
    factions = collections.Counter()
    keys = collections.Counter()
    feats = collections.Counter()
    anchors = collections.defaultdict(list)
    for o in m["objects"]:
        t = tpls[o["template"]]
        cls, sub = t["id"], t["subid"]
        keys[f"{t['def'].lower()}|{cls}|{sub}"] += 1
        x, y, z = o["pos"]
        anchors[(z, x, y)].append(cls)
        if cls == TOWN:
            factions[FACTIONS[sub] if 0 <= sub < len(FACTIONS) else f"town{sub}"] += 1
        elif cls == RTOWN:
            factions["random"] += 1
        if cls in (SEER, QGUARD) and (o.get("mission", 0) not in (0, -1, 255) or o.get("quests")):
            feats["seer hut / quest guard contents"] += 1
        if cls in (EVENT, PANDORA) and (o.get("mg") or _payload(o, ("exp", "mana", "morale", "luck", "resources",
                                                                      "primary", "skills", "arts", "spells",
                                                                      "creatures"))):
            feats["event / Pandora contents"] += 1
        if cls in (HERO, RHERO) and any(o.get(k) for k in ("has_name", "has_bio", "has_exp", "has_skills",
                                                             "has_army", "has_spells", "has_primary", "has_portrait")):
            feats["custom placed heroes"] += 1
        if cls in (TOWN, RTOWN) and (o.get("custom_buildings") or o.get("has_name") or o.get("events")):
            feats["town customization"] += 1
        if cls in MONSTERS and o.get("has_message"):
            feats["quest text (monster messages)"] += 1
    vt = h["victory"].get("type", -1)
    lt = h["loss"].get("type", -1)
    if vt not in (-1, None):
        feats["special victory"] += 1
    if lt not in (-1, None):
        feats["special loss"] += 1
    if h.get("teams"):
        feats["teams"] += 1
    if m.get("rumors"):
        feats["rumors"] += 1
    if m.get("events"):
        feats["timed events"] += 1
    if any(x.get("custom") for x in (m.get("heroes") or {}).get("heroes", [])):
        feats["custom heroes (global)"] += 1
    coll = [v for v in anchors.values() if len(v) > 1]
    coll_cls = collections.Counter()
    for v in coll:
        kinds = sorted({"hero" if c in (HERO, RHERO, PLACEHOLDER) else "town" if c in (TOWN, RTOWN) else
                        "monster" if c in MONSTERS else "other" for c in v})
        coll_cls["+".join(kinds)] += len(v)
    players = sum(1 for p in h["players"] if p["can_human"] or p["can_ai"])
    desc = (h.get("description") or "") + " " + (h.get("name") or "")
    tmpl = None
    for word in ("template", "Template", "RMG", "random map"):
        if word in desc:
            tmpl = "mentioned"
    sig = hashlib.md5(bytes(m["terrain"]["tiles"]) + json.dumps(sorted(keys.items())).encode()).hexdigest()
    return {"path": str(path), "name": Path(path).name, "format": f"0x{m['version']:02x}/{m.get('hota_sub', -1)}",
            "size": S, "underground": bool(h["underground"]), "players": players, "factions": dict(factions),
            "victory": VICTORY.get(vt, str(vt)), "loss": LOSS.get(lt, str(lt)), "features": dict(feats),
            "objects": len(m["objects"]), "anchor_objects_colliding": sum(len(v) for v in coll),
            "collision_kinds": dict(coll_cls), "template_mention": tmpl, "keys": dict(keys),
            "terrain_share": {TERRAINS[i]: round(float(((ter == i) & land).sum() / max(land.sum(), 1)), 4)
                              for i in range(len(TERRAINS)) if ((ter == i) & land).any()},
            "md5_file": hashlib.md5(raw).hexdigest(), "md5_content": sig}


def _hash_layers(p):
    d = np.load(p)
    t, r, v = d["terrain"], d["road"], d["river"]
    S = t.shape[1]
    exact = hashlib.md5(t.tobytes() + r.tobytes() + v.tobytes() + bytes([t.shape[0]])).hexdigest()
    k = max(1, S // 8)
    sk = t[:, ::k, ::k]
    return Path(p).stem, exact, hashlib.md5(sk.tobytes() + bytes([t.shape[0], S & 255])).hexdigest()


def _scan_rec(p):
    d = np.load(p)
    o = d["objects"]
    tp = d["templates"]
    keys = collections.Counter()
    fac = collections.Counter()
    for r in o:
        t = str(tp[r[5]]).split("|")
        keys[f"{t[0].lower()}|{r[3]}|{r[4]}"] += 1
        if r[3] == TOWN:
            fac[FACTIONS[r[4]] if 0 <= r[4] < len(FACTIONS) else f"town{r[4]}"] += 1
        elif r[3] == RTOWN:
            fac["random"] += 1
    ter = d["terrain"]
    return {"keys": dict(keys), "factions": dict(fac), "meta": json.loads(str(d["meta"])),
            "terrains": sorted(set(np.unique(ter).tolist()))}


def table(counter, total=None, head=("value", "maps")):
    total = total or sum(counter.values())
    rows = [f"| {head[0]} | {head[1]} | share |", "|---|---:|---:|"]
    for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0]))):
        rows.append(f"| {k} | {v} | {v / max(total, 1):.1%} |")
    return "\n".join(rows)


def load_json(name):
    p = REP / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--vcmi-sample", type=int, default=5000)
    a = ap.parse_args()
    out = {}
    tr, va, te = set(split("classic_train")), set(split("classic_val")), set(split("classic_test"))
    paths = sorted(glob.glob(str(GAME / "Maps" / "*.h3m")))
    hota_paths = sorted(glob.glob(str(GAME / "random_maps" / "*.h3m")))
    with Pool(a.jobs) as pool:
        cl = pool.map(scan_h3m, paths, chunksize=4)
        ho = pool.map(scan_h3m, hota_paths)
        lay = sorted(glob.glob(str(DATA / "rmg_pretrain" / "v1" / "layers" / "*.npz")))
        hashes = pool.map(_hash_layers, lay, chunksize=64)
        recs = sorted(glob.glob(str(DATA / "ds" / "vcmi" / "*.npz")))
        sample = random.Random(0).sample(recs, min(a.vcmi_sample, len(recs)))
        vr = pool.map(_scan_rec, sample, chunksize=32)
    errors = [c for c in cl if "error" in c]
    cl = [c for c in cl if "error" not in c]
    for c in cl:
        c["split"] = "train" if c["name"] in tr else "val" if c["name"] in va else "test" if c["name"] in te else "excluded"
    man = [json.loads(l) for l in (DATA / "rmg_pretrain" / "v1" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    man = [r for r in man if r.get("ok")]

    md = ["# Phase 0 audit", "",
          "> **Random-map source: VCMI.** HotA's own random map generator could not be scripted",
          "> (branch B1: desktop GUI automation is not permitted in this environment), so pretraining",
          "> uses 49,991 maps from VCMI's random map generator (VCMI 1.7.5, HotA templates and content via",
          "> the HotA mod for VCMI), labelled source \"vcmi\". Only 4 genuine HotA random maps exist locally.",
          ""]
    # gate
    rt, rtl, zn, sz = (load_json(n) for n in ("phase0_roundtrip.json", "phase0_retile.json",
                                              "phase0_zones.json", "phase0_sizes.json"))
    md += ["## Phase 0 gate", ""]
    gate = {}
    if rt:
        s = rt.get("summary_last_run") or rt.get("summary")
        for k in ("classic", "vcmi", "hota"):
            if k in s:
                v = s[k]
                gate[f"roundtrip_{k}"] = v["pass"] / max(v["maps"], 1)
        md += ["| Check | Result | Pass rule | Status |", "|---|---|---|---|"]
        for k, rule in (("classic", 0.98), ("vcmi", 0.98)):
            if k in s:
                v = s[k]
                ok = v["pass"] / max(v["maps"], 1) >= rule
                md.append(f"| Round-trip + load, {k} | {v['pass']}/{v['maps']} ({v['pass'] / max(v['maps'], 1):.1%}) "
                          f"equal {v.get('equal')}, L1 {v.get('L1')}, L2 {v.get('L2')} | >= {rule:.0%} | {'PASS' if ok else 'FAIL'} |")
        if "hota" in s:
            v = s["hota"]
            md.append(f"| Round-trip + load, HotA random | {v['pass']}/{v['maps']} | (info) | |")
        nc = s.get("new_content_maps", {})
        ncok = bool(nc) and all(nc.values())
        md.append(f"| New-content check (Cove, Factory, Bulwark, Highlands, Wasteland) | "
                  + ", ".join(f"{k} {v}" for k, v in nc.items()) + f" maps | each >= 1 | {'PASS' if ncok else 'FAIL'} |")
        gate["new_content"] = ncok
    else:
        md.append("Round-trip report missing.")
    if rtl:
        s = rtl["summary"]
        ok = s["pass"] == s["maps"]
        md.append(f"| Autotiler test (types unchanged + L2 load after re-tiling) | {s['pass']}/{s['maps']} | 100% types, >= 98% load | {'PASS' if ok else 'FAIL'} |")
        md.append("| Autotiler sprites: original sprite allowed by the tables for its neighbour pattern | "
                  + ", ".join(f"{k} {s[k]['terrain_orig_in_support']:.1%}" for k in ("classic-val", "hota", "vcmi") if k in s)
                  + " | (info; sprites are sampled per pattern, so exact agreement is not a target) | |")
        gate["autotiler"] = ok
    if sz:
        ok = all(r["pass"] for r in sz["rows"])
        md.append(f"| Sizes above 144 (write, re-read, load) | {sum(r['pass'] for r in sz['rows'])}/{len(sz['rows'])} | all | {'PASS' if ok else 'FAIL'} |")
        gate["sizes"] = ok
    md.append("| Audit written | this file | | PASS |")
    md.append("")
    md.append("Load levels: L1 = strict re-parse (decode, re-encode to identical bytes, zero trailer); L2 = VCMI "
              "headless load (CMapService::loadMap through the installed VCMI library); L3 = opened in the HotA "
              "editor: not automated (branch B2), so delivered maps say \"not yet opened in HotA\".")
    md.append("")

    # counts
    md += ["## Classic maps: counts (all 334 files)", "",
           f"Parsed {len(cl)} of {len(paths)}; parse errors: {len(errors)}. Splits: train {sum(c['split'] == 'train' for c in cl)}, "
           f"val {sum(c['split'] == 'val' for c in cl)}, test {sum(c['split'] == 'test' for c in cl)} "
           f"(test maps are counted here only; nothing below is used for model selection).", ""]
    fmt_names = {"0x0e/-1": "RoE (0x0e)", "0x15/-1": "AB (0x15)", "0x1c/-1": "SoD (0x1c)"}
    md += ["### Format revision", "", table(collections.Counter(fmt_names.get(c["format"], "HotA " + c["format"]) for c in cl)), ""]
    md += ["### Size", "", table(collections.Counter(c["size"] for c in cl)), ""]
    md += ["### Underground", "", table(collections.Counter("yes" if c["underground"] else "no" for c in cl)), ""]
    md += ["### Player count", "", table(collections.Counter(c["players"] for c in cl)), ""]
    fac = collections.Counter()
    fac_maps = collections.Counter()
    for c in cl:
        fac.update(c["factions"])
        fac_maps.update(c["factions"].keys())
    md += ["### Factions (placed towns)", "", "| faction | towns | maps with it |", "|---|---:|---:|"]
    md += [f"| {k} | {fac[k]} | {fac_maps[k]} |" for k in sorted(fac, key=lambda k: -fac[k])]
    md += ["", "### RMG template", "",
           f"Classic maps are hand-made: no map records an RMG template. Descriptions or names that mention "
           f"\"template\", \"RMG\" or \"random map\": {sum(1 for c in cl if c['template_mention'])}.", ""]
    md += ["### Victory / loss conditions", "", table(collections.Counter(c["victory"] for c in cl), head=("victory", "maps")), "",
           table(collections.Counter(c["loss"] for c in cl), head=("loss", "maps")), ""]

    # random counts
    md += ["## Random maps: counts", "",
           f"VCMI: {len(man)} maps (manifest). HotA genuine random maps: {len(ho)} "
           f"({', '.join(sorted(h['format'] for h in ho if 'format' in h))}).", ""]
    md += ["### VCMI size", "", table(collections.Counter(r["size"] for r in man)), ""]
    md += ["### VCMI underground", "", table(collections.Counter("yes" if r["levels"] == 2 else "no" for r in man)), ""]
    md += ["### VCMI player count", "", table(collections.Counter(r["players"] for r in man)), ""]
    tc = collections.Counter(r["template"] for r in man)
    md += ["### VCMI RMG template (from the generator, top 25 of %d)" % len(tc), "",
           table(collections.Counter(dict(tc.most_common(25))), total=len(man)), ""]
    vfac = collections.Counter()
    vfac_maps = collections.Counter()
    for r in vr:
        vfac.update(r["factions"])
        vfac_maps.update(r["factions"].keys())
    md += [f"### VCMI factions (sample of {len(vr)} encoded maps)", "", "| faction | towns | maps with it |", "|---|---:|---:|"]
    md += [f"| {k} | {vfac[k]} | {vfac_maps[k]} |" for k in sorted(vfac, key=lambda k: -vfac[k])]
    md += ["", "### HotA random maps", "", "| map | format | size | underground | players | factions |", "|---|---|---:|---|---:|---|"]
    md += [f"| {h['name']} | {h['format']} | {h['size']} | {h['underground']} | {h['players']} | "
           f"{', '.join(f'{k} {v}' for k, v in h['factions'].items())} |" for h in ho if "format" in h]
    md.append("")

    # duplicates
    groups = json.loads((SPLITS / "classic_groups.json").read_text(encoding="utf-8"))
    exact_file = collections.Counter(c["md5_file"] for c in cl)
    exact_content = collections.Counter(c["md5_content"] for c in cl)
    ef = sum(v for v in exact_file.values() if v > 1)
    ec = sum(v for v in exact_content.values() if v > 1)
    ex = collections.Counter(h[1] for h in hashes)
    nx = collections.Counter(h[2] for h in hashes)
    md += ["## Duplicates", "",
           f"- Classic, exact file duplicates: {ef} maps in {sum(1 for v in exact_file.values() if v > 1)} groups.",
           f"- Classic, identical content (terrain + object templates; e.g. allied/normal variants with only header changes): "
           f"{ec} maps in {sum(1 for v in exact_content.values() if v > 1)} groups.",
           f"- Classic, near-duplicates (terrain agreement >= {groups['near_threshold']}, splits/classic_groups.json): "
           f"{sum(len(g) for g in groups['groups'])} maps in {len(groups['groups'])} groups; every group sits in one split.",
           f"- VCMI, exact duplicates (terrain+road+river identical): {sum(v for v in ex.values() if v > 1)} maps in "
           f"{sum(1 for v in ex.values() if v > 1)} groups, of {len(hashes)}.",
           f"- VCMI, same 1/8 terrain sketch (near-duplicate candidates): {sum(v for v in nx.values() if v > 1)} maps in "
           f"{sum(1 for v in nx.values() if v > 1)} groups.",
           "- HotA mod map packs: 65 of their 80 maps are identical to classic maps; they are not used as a separate set.", ""]

    # vocabulary
    ctrain = [c for c in cl if c["split"] in ("train", "val")]
    ck = collections.Counter()
    for c in ctrain:
        ck.update(c["keys"])
    vk = collections.Counter()
    for r in vr:
        vk.update(r["keys"])
    cls_of = lambda k: tuple(int(x) for x in k.split("|")[1:])  # noqa: E731
    cc = collections.Counter()
    for k, v in ck.items():
        cc[cls_of(k)] += v
    vc = collections.Counter()
    for k, v in vk.items():
        vc[cls_of(k)] += v
    from h3m.layers import load_vocab
    try:
        voc = load_vocab()
        names = {tuple(t["h3m"]): t.get("name") for t in voc.tokens if t.get("h3m")}
    except Exception:  # noqa: BLE001
        names = {}
    nm = lambda k: names.get(k, "")  # noqa: E731
    ctot, vtot = sum(cc.values()), sum(vc.values())
    miss_c = {k: v for k, v in cc.items() if k not in vc}
    rare_c = {k: v for k, v in cc.items() if k in vc and vc[k] / vtot < 0.1 * v / ctot}
    miss_v = {k: v for k, v in vc.items() if k not in cc}
    tk_c = set(ck)
    tk_v = set(vk)
    md += ["## Vocabulary coverage", "",
           f"Classic train+val ({len(ctrain)} maps) vs VCMI sample ({len(vr)} maps). Keys: object type = (class, subclass); "
           f"template = (def, class, subclass).", "",
           f"- Object types: classic {len(cc)}, VCMI {len(vc)}, shared {len(set(cc) & set(vc))}.",
           f"- Templates: classic {len(tk_c)}, VCMI {len(tk_v)}, shared {len(tk_c & tk_v)}.",
           f"- Classic object instances whose type never appears in the VCMI sample: {sum(miss_c.values())} of {ctot} "
           f"({sum(miss_c.values()) / ctot:.2%}), {len(miss_c)} types.",
           f"- Classic object instances whose type is >10x rarer (per object) in VCMI: {sum(rare_c.values())} "
           f"({sum(rare_c.values()) / ctot:.2%}), {len(rare_c)} types.",
           f"- Classic template instances whose template never appears in VCMI: "
           f"{sum(v for k, v in ck.items() if k not in tk_v)} ({sum(v for k, v in ck.items() if k not in tk_v) / ctot:.2%}).",
           "", "### Classic types missing from the random maps (top 25 by count)", "",
           "| class | subclass | name | classic instances |", "|---:|---:|---|---:|"]
    md += [f"| {k[0]} | {k[1]} | {nm(k)} | {v} |" for k, v in sorted(miss_c.items(), key=lambda kv: -kv[1])[:25]]
    md += ["", "### Classic types much rarer in the random maps (top 15)", "",
           "| class | subclass | name | classic / 1k objects | VCMI / 1k objects |", "|---:|---:|---|---:|---:|"]
    md += [f"| {k[0]} | {k[1]} | {nm(k)} | {1000 * v / ctot:.2f} | {1000 * vc[k] / vtot:.3f} |"
           for k, v in sorted(rare_c.items(), key=lambda kv: -kv[1])[:15]]
    md += ["", f"### Random-map types never in the classic maps (HotA-only and VCMI-specific; {len(miss_v)} types, "
           f"{sum(miss_v.values()) / vtot:.2%} of VCMI objects; top 30)", "",
           "| class | subclass | name | VCMI instances |", "|---:|---:|---|---:|"]
    md += [f"| {k[0]} | {k[1]} | {nm(k)} | {v} |" for k, v in sorted(miss_v.items(), key=lambda kv: -kv[1])[:30]]
    hterr = collections.Counter()
    for r in vr:
        for t in r["terrains"]:
            if t in HOTA_ONLY_TERRAIN:
                hterr[TERRAINS[t]] += 1
    cterr = collections.Counter()
    for c in cl:
        for t in c["terrain_share"]:
            if t in ("Highlands", "Wasteland"):
                cterr[t] += 1
    md += ["", "### HotA-only content", "",
           "| content | classic maps containing it | VCMI sample maps containing it |", "|---|---:|---:|"]
    for f in ("Cove", "Factory", "Bulwark"):
        md.append(f"| {f} town | {fac_maps.get(f, 0)} | {vfac_maps.get(f, 0)} |")
    for t in ("Highlands", "Wasteland"):
        md.append(f"| {t} terrain | {cterr.get(t, 0)} | {hterr.get(t, 0)} |")
    md.append("")

    # out-of-scope
    feats = collections.Counter()
    anyf = 0
    for c in cl:
        feats.update(c["features"].keys())
        anyf += bool(c["features"])
    md += ["## Out-of-scope features in classic maps", "",
           "These are written with defaults and not modelled (task scope). The share is of all classic maps.", "",
           f"Maps using at least one: {anyf} of {len(cl)} ({anyf / len(cl):.1%}).", "",
           table(feats, total=len(cl), head=("feature", "maps")), ""]

    # collisions
    cobj = sum(c["objects"] for c in cl)
    ccoll = sum(c["anchor_objects_colliding"] for c in cl)
    kinds = collections.Counter()
    for c in cl:
        kinds.update(c["collision_kinds"])
    vobj = sum(r["meta"]["objects"] for r in vr)
    vcoll = sum(r["meta"]["anchor_collisions"] for r in vr)
    vhero = sum(r["meta"].get("hero_on_object", 0) for r in vr)
    md += ["## Anchor collisions", "",
           "An anchor collision is two or more objects sharing one anchor tile (bottom-right of the footprint).",
           "Handling (task default): heroes go in a separate list, and any other collision keeps both objects.",
           "The set model needs nothing more. The grid model rasterizes a second anchor layer.", "",
           f"- Classic: {ccoll} of {cobj} objects ({ccoll / max(cobj, 1):.2%}) share an anchor.",
           f"- VCMI sample: {vcoll} of {vobj} ({vcoll / max(vobj, 1):.2%}). Heroes on an object anchor: {vhero}.", "",
           "Classic collisions by the kinds of objects involved:", "", table(kinds, total=ccoll, head=("kinds", "objects")), ""]

    # zones
    md += ["## Zone statistics (derived zone layer, mapgen/zones.py)", ""]
    if zn:
        s = zn["summary"]
        md += [f"- VCMI maps vs their template ({s['maps']} maps): major zones (>= 1% of the level's tiles) match the "
               f"expected free-movement regions exactly in {s['major_exact']:.1%}, within +-1 in {s['major_within_1']:.1%}; "
               f"correlation {s['major_corr']}; mean ratio {s['major_mean_ratio']} (expected mean {s['expected_mean']}, "
               f"measured {s['major_mean']}). Counting every zone of >= 12 tiles, the ratio is {s['all_zones_mean_ratio']}.",
               f"- Classic train/val: major zones per map {s['classic_major_mean']}, all zones {s['classic_zones_mean']}.",
               "- Renders of 20 classic maps: reports/phase0_zones/.",
               "- Decision (H9): zone ids are not diffused. The zone graph serves evaluation, repair and the preference "
               "features; layout conditioning uses the 1/8 terrain sketch (the task's fallback).", ""]
    # exclusions
    md += ["## Excluded maps", ""]
    exc = []
    for e in errors:
        exc.append(f"| {Path(e['path']).name} | parse error: {e['error']} |")
    if rt:
        for p, r in rt.get("rows", {}).items():
            if r.get("set") == "classic" and not r.get("pass"):
                exc.append(f"| {Path(p).name} | round-trip: {(r.get('diffs') or [r.get('load_error')])[0]} |")
    md += (["| map | reason |", "|---|---|"] + exc) if exc else ["None: every classic map parses, round-trips and loads."]
    md.append("")
    out = {"gate": gate, "classic_maps": len(cl), "errors": errors, "vcmi_maps": len(man),
           "classic": [{k: v for k, v in c.items() if k != "keys"} for c in cl]}
    REP.mkdir(exist_ok=True)
    (REP / "phase0_audit.md").write_text("\n".join(md), encoding="utf-8")
    (REP / "phase0_audit.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print("\n".join(md[:60]))


if __name__ == "__main__":
    main()
