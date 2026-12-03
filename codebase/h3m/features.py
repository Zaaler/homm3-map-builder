"""Format feature levels for .h3m files (RoE / AB / SoD / HotA subrevisions).

Layout knowledge follows VCMI's open-source loader (lib/mapping/MapFeaturesH3M.cpp),
used as a specification reference only.
"""
from dataclasses import dataclass, replace

ROE, AB, SOD, CHR, HOTA, WOG = 0x0E, 0x15, 0x1C, 0x1D, 0x20, 0x33
FORMAT_NAMES = {ROE: "RoE", AB: "AB", SOD: "SoD", CHR: "Chr", HOTA: "HotA", WOG: "WoG"}

MAP_SIZES = {"S": 36, "M": 72, "L": 108, "XL": 144, "H": 180, "XH": 216, "G": 252}


@dataclass(frozen=True)
class Features:
    version: int
    hota: int = -1          # HotA subrevision, -1 when not HotA
    ab: bool = False
    sod: bool = False
    factions_bytes: int = 1
    heroes_bytes: int = 16
    artifacts_bytes: int = 16
    skills_bytes: int = 4
    resources_count: int = 7
    spells_bytes: int = 9
    buildings_bytes: int = 6
    artifact_slots: int = 18
    heroes_count: int = 128
    artifacts_count: int = 127
    factions_count: int = 8
    terrains_count: int = 10

    def h(self, level: int) -> bool:
        """True when the file is HotA with subrevision >= level (VCMI levelHOTA<n>)."""
        return self.hota >= level

    @property
    def h0(self):
        return self.hota >= 0


def features_for(version: int, hota_sub: int = -1) -> Features:
    f = Features(version=version)
    if version == ROE:
        return f
    f = replace(f, ab=True, factions_bytes=2, heroes_bytes=20, artifacts_bytes=17,
                heroes_count=156, artifacts_count=129, factions_count=9)
    if version == AB:
        return f
    f = replace(f, sod=True, artifacts_bytes=18, artifacts_count=144, artifact_slots=19)
    if version in (SOD, CHR, WOG):
        return f
    if version != HOTA:
        raise ValueError(f"unsupported map format 0x{version:02x}")
    if hota_sub < 0 or hota_sub > 10:
        raise ValueError(f"unsupported HotA subrevision {hota_sub}")
    f = replace(f, hota=hota_sub, artifacts_bytes=21, heroes_bytes=23, terrains_count=12,
                factions_count=10, heroes_count=178, artifacts_count=163)
    if hota_sub >= 3:
        f = replace(f, artifacts_count=165, heroes_count=179)
    if hota_sub >= 5:
        f = replace(f, factions_count=11, artifacts_count=166, heroes_count=198, heroes_bytes=25)
    if hota_sub >= 7:
        f = replace(f, factions_count=12, heroes_count=215, heroes_bytes=27)
    return f
