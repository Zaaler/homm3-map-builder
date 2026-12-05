# Phase 0 audit

> **Random-map source: VCMI.** HotA's own random map generator could not be scripted
> (branch B1: desktop GUI automation is not permitted in this environment), so pretraining
> uses 49,991 maps from VCMI's random map generator (VCMI 1.7.5, HotA templates and content via
> the HotA mod for VCMI), labelled source "vcmi". Only 4 genuine HotA random maps exist locally.

## Phase 0 gate

| Check | Result | Pass rule | Status |
|---|---|---|---|
| Round-trip + load, classic | 334/334 (100.0%) equal 334, L1 334, L2 334 | >= 98% | PASS |
| Round-trip + load, vcmi | 996/996 (100.0%) equal 996, L1 996, L2 996 | >= 98% | PASS |
| Round-trip + load, HotA random | 4/4 | (info) | |
| New-content check (Cove, Factory, Bulwark, Highlands, Wasteland) | Cove 472, Factory 443, Bulwark 420, Highlands 483, Wasteland 479 maps | each >= 1 | PASS |
| Autotiler test (types unchanged + L2 load after re-tiling) | 74/74 | 100% types, >= 98% load | PASS |
| Autotiler sprites: original sprite allowed by the tables for its neighbour pattern | classic-val 86.7%, hota 88.4%, vcmi 80.0% | (info; sprites are sampled per pattern, so exact agreement is not a target) | |
| Sizes above 144 (write, re-read, load) | 6/6 | all | PASS |
| Audit written | this file | | PASS |

Load levels: L1 = strict re-parse (decode, re-encode to identical bytes, zero trailer); L2 = VCMI headless load (CMapService::loadMap through the installed VCMI library); L3 = opened in the HotA editor: not automated (branch B2), so delivered maps say "not yet opened in HotA".

## Classic maps: counts (all 334 files)

Parsed 334 of 334; parse errors: 0. Splits: train 270, val 30, test 34 (test maps are counted here only; nothing below is used for model selection).

### Format revision

| value | maps | share |
|---|---:|---:|
| SoD (0x1c) | 152 | 45.5% |
| HotA 0x20/9 | 68 | 20.4% |
| AB (0x15) | 56 | 16.8% |
| RoE (0x0e) | 51 | 15.3% |
| HotA 0x20/3 | 4 | 1.2% |
| HotA 0x20/1 | 3 | 0.9% |

### Size

| value | maps | share |
|---|---:|---:|
| 72 | 112 | 33.5% |
| 144 | 97 | 29.0% |
| 108 | 63 | 18.9% |
| 36 | 50 | 15.0% |
| 252 | 9 | 2.7% |
| 180 | 2 | 0.6% |
| 216 | 1 | 0.3% |

### Underground

| value | maps | share |
|---|---:|---:|
| yes | 247 | 74.0% |
| no | 87 | 26.0% |

### Player count

| value | maps | share |
|---|---:|---:|
| 8 | 85 | 25.4% |
| 4 | 75 | 22.5% |
| 5 | 43 | 12.9% |
| 3 | 38 | 11.4% |
| 6 | 37 | 11.1% |
| 2 | 33 | 9.9% |
| 7 | 19 | 5.7% |
| 1 | 4 | 1.2% |

### Factions (placed towns)

| faction | towns | maps with it |
|---|---:|---:|
| random | 1673 | 206 |
| Castle | 465 | 145 |
| Stronghold | 380 | 124 |
| Rampart | 364 | 134 |
| Inferno | 363 | 126 |
| Tower | 350 | 132 |
| Dungeon | 350 | 127 |
| Fortress | 314 | 124 |
| Necropolis | 308 | 107 |
| Conflux | 238 | 70 |
| Cove | 73 | 33 |
| Factory | 17 | 8 |
| Bulwark | 5 | 2 |

### RMG template

Classic maps are hand-made: no map records an RMG template. Descriptions or names that mention "template", "RMG" or "random map": 0.

### Victory / loss conditions

| victory | maps | share |
|---|---:|---:|
| standard | 219 | 65.6% |
| capture town | 34 | 10.2% |
| acquire artifact | 14 | 4.2% |
| defeat monster | 13 | 3.9% |
| build grail | 12 | 3.6% |
| defeat hero | 10 | 3.0% |
| transport artifact | 9 | 2.7% |
| flag dwellings | 8 | 2.4% |
| flag mines | 6 | 1.8% |
| accumulate creatures | 3 | 0.9% |
| accumulate resources | 3 | 0.9% |
| eliminate monsters | 1 | 0.3% |
| survive time | 1 | 0.3% |
| upgrade town | 1 | 0.3% |

| loss | maps | share |
|---|---:|---:|
| standard | 284 | 85.0% |
| time expires | 27 | 8.1% |
| lose hero | 18 | 5.4% |
| lose town | 5 | 1.5% |

## Random maps: counts

VCMI: 49991 maps (manifest). HotA genuine random maps: 4 (0x20/6, 0x20/7, 0x20/7, 0x20/7).

### VCMI size

| value | maps | share |
|---|---:|---:|
| 72 | 12500 | 25.0% |
| 108 | 12498 | 25.0% |
| 144 | 12497 | 25.0% |
| 36 | 12496 | 25.0% |

### VCMI underground

| value | maps | share |
|---|---:|---:|
| yes | 24997 | 50.0% |
| no | 24994 | 50.0% |

### VCMI player count

| value | maps | share |
|---|---:|---:|
| 2 | 28719 | 57.4% |
| 3 | 8177 | 16.4% |
| 4 | 5904 | 11.8% |
| 6 | 2414 | 4.8% |
| 5 | 2231 | 4.5% |
| 8 | 1429 | 2.9% |
| 7 | 1117 | 2.2% |

### VCMI RMG template (from the generator, top 25 of 106)

| value | maps | share |
|---|---:|---:|
| vcmi:Golems Aplenty | 1291 | 2.6% |
| vcmi:2SM4d | 1290 | 2.6% |
| vcmi:4SM0d | 1290 | 2.6% |
| vcmi:Poor Jebus | 970 | 1.9% |
| vcmi:Ready or Not | 969 | 1.9% |
| vcmi:2SM2f | 964 | 1.9% |
| vcmi:7SB0b | 964 | 1.9% |
| vcmi:2SM2f(2) | 960 | 1.9% |
| vcmi:8MM6 | 823 | 1.6% |
| vcmi:Dwarven Tunnels | 822 | 1.6% |
| vcmi:Newcomers | 822 | 1.6% |
| vcmi:Worlds at War | 822 | 1.6% |
| vcmi:Cube | 821 | 1.6% |
| vcmi:2SM2i | 811 | 1.6% |
| vcmi:3SB0b | 811 | 1.6% |
| vcmi:2SM2b | 810 | 1.6% |
| vcmi:2SM2h | 810 | 1.6% |
| vcmi:2SM2h(2) | 810 | 1.6% |
| vcmi:2SM2i(2) | 810 | 1.6% |
| vcmi:5SB0b | 810 | 1.6% |
| vcmi:2SM0k | 809 | 1.6% |
| vcmi:6SM0d | 809 | 1.6% |
| vcmi:2SM2b(2) | 808 | 1.6% |
| vcmi:5SB0a | 808 | 1.6% |
| vcmi:2SM4d(2) | 776 | 1.6% |

### VCMI factions (sample of 5000 encoded maps)

| faction | towns | maps with it |
|---|---:|---:|
| Necropolis | 5155 | 2506 |
| Tower | 3801 | 2427 |
| Inferno | 3709 | 2186 |
| Rampart | 3600 | 2344 |
| Fortress | 3546 | 2376 |
| Conflux | 3478 | 2243 |
| Dungeon | 3432 | 2169 |
| Castle | 3355 | 2197 |
| Stronghold | 3327 | 2277 |
| Cove | 3242 | 2212 |
| Factory | 3155 | 2170 |
| Bulwark | 3100 | 2138 |

### HotA random maps

| map | format | size | underground | players | factions |
|---|---|---:|---|---:|---|
| Zaalmighty21 2024.07.21 06;09 default.h3m | 0x20/6 | 36 | True | 4 | Factory 3, Necropolis 1 |
| Zaalmighty21 2025.12.06 04;38 default.h3m | 0x20/7 | 108 | True | 6 | Castle 2, Dungeon 2, Necropolis 2, Inferno 1, Rampart 1 |
| Zaalmighty21 2025.12.07 05;02 default.h3m | 0x20/7 | 144 | True | 4 | Stronghold 1, Dungeon 1, Factory 3, Inferno 1, Tower 4, Rampart 2, Cove 1, Necropolis 1 |
| Zaalmighty21,Player2 2025.12.06 04;36 default.h3m | 0x20/7 | 108 | True | 6 | Castle 1, Conflux 4, Rampart 1, Stronghold 1, Tower 1 |

## Duplicates

- Classic, exact file duplicates: 0 maps in 0 groups.
- Classic, identical content (terrain + object templates; e.g. allied/normal variants with only header changes): 60 maps in 29 groups.
- Classic, near-duplicates (terrain agreement >= 0.75, splits/classic_groups.json): 105 maps in 48 groups; every group sits in one split.
- VCMI, exact duplicates (terrain+road+river identical): 0 maps in 0 groups, of 49991.
- VCMI, same 1/8 terrain sketch (near-duplicate candidates): 11 maps in 4 groups.
- HotA mod map packs: 65 of their 80 maps are identical to classic maps; they are not used as a separate set.

## Vocabulary coverage

Classic train+val (300 maps) vs VCMI sample (5000 maps). Keys: object type = (class, subclass); template = (def, class, subclass).

- Object types: classic 873, VCMI 598, shared 547.
- Templates: classic 2376, VCMI 1565, shared 1386.
- Classic object instances whose type never appears in the VCMI sample: 160297 of 1529019 (10.48%), 326 types.
- Classic object instances whose type is >10x rarer (per object) in VCMI: 86995 (5.69%), 7 types.
- Classic template instances whose template never appears in VCMI: 249667 (16.33%).

### Classic types missing from the random maps (top 25 by count)

| class | subclass | name | classic instances |
|---:|---:|---|---:|
| 229 | 0 | magicClouds/object | 13224 |
| 125 | 0 | kelp/object | 12550 |
| 73 | 0 | randomMonsterLevel2/object | 7144 |
| 74 | 0 | randomMonsterLevel3/object | 6985 |
| 225 | 0 | favorableWinds/object | 6970 |
| 124 | 0 | hole/object | 6347 |
| 75 | 0 | randomMonsterLevel4/object | 5815 |
| 72 | 0 | randomMonsterLevel1/object | 5410 |
| 26 | 0 | event/object | 5283 |
| 162 | 0 | randomMonsterLevel5/object | 4519 |
| 163 | 0 | randomMonsterLevel6/object | 3807 |
| 164 | 0 | randomMonsterLevel7/object | 3395 |
| 231 | 0 | rocklands/object | 3077 |
| 141 | 1 | dunes/dunes | 2849 |
| 228 | 0 | lucidPools/object | 2781 |
| 215 | 0 | questGuard/object | 2741 |
| 222 | 0 | cloverField/object | 2617 |
| 230 | 0 | magicPlainsDUPLICATE/object | 2581 |
| 226 | 0 | fieryFields/object | 2419 |
| 223 | 0 | cursedGroundDUPLICATE/object | 2333 |
| 139 | 28 | reedGrass/reedGrass | 2271 |
| 88 | 0 |  | 2013 |
| 141 | 0 | crackedIce/crackedIce08 | 1799 |
| 47 | 0 |  | 1753 |
| 91 | 0 | sign/object | 1708 |

### Classic types much rarer in the random maps (top 15)

| class | subclass | name | classic / 1k objects | VCMI / 1k objects |
|---:|---:|---|---:|---:|
| 199 | 0 | treesDUPLICATE/object | 42.84 | 3.683 |
| 29 | 0 | flotsam/flotsam | 9.36 | 0.847 |
| 140 | 1 | stone/stone | 2.47 | 0.234 |
| 24 | 0 | derelictShip/derelictShip | 0.96 | 0.083 |
| 115 | 0 | hotaBushes/hotaBushes | 0.47 | 0.023 |
| 56 | 0 | oasis/oasis | 0.43 | 0.033 |
| 27 | 0 | eyeOfTheMagi/object | 0.36 | 0.002 |

### Random-map types never in the classic maps (HotA-only and VCMI-specific; 51 types, 2.26% of VCMI objects; top 30)

| class | subclass | name | VCMI instances |
|---:|---:|---|---:|
| 88 | 1 | shrineOfMagicLevel1/shrineOfMagicLevel1 | 105085 |
| 89 | 1 | shrineOfMagicLevel2/shrineOfMagicLevel2 | 25938 |
| 147 | 2 | rock/wastelandStones | 17301 |
| 147 | 3 | rock/wastelandStones2 | 16531 |
| 90 | 1 | shrineOfMagicLevel3/shrineOfMagicLevel3 | 16251 |
| 54 | 171 | monster/halflingGrenadier | 14684 |
| 126 | 1 | lake/hotaHLakes | 12320 |
| 147 | 1 | rock/hotaPuddle | 9729 |
| 151 | 1 | skull/hotaSkulls | 7628 |
| 54 | 175 | monster/bellwetherArmadillo | 7285 |
| 54 | 190 | monster/snowElf | 3743 |
| 54 | 191 | monster/steelElf | 3656 |
| 54 | 193 | monster/yetiRunemaster | 3436 |
| 54 | 196 | monster/mammoth | 3352 |
| 54 | 197 | monster/warMammoth | 3148 |
| 54 | 177 | monster/sentinelAutomaton | 2875 |
| 54 | 184 | monster/hotaDreadnought | 1681 |
| 54 | 198 | monster/jotunn | 1529 |
| 8 | 6 | boat/boatBulwark | 1368 |
| 54 | 199 | monster/jotunnWarlord | 1264 |
| 45 | 25 | monolithTwoWay/monolith26 | 376 |
| 45 | 26 | monolithTwoWay/monolith27 | 344 |
| 45 | 27 | monolithTwoWay/monolith28 | 326 |
| 45 | 28 | monolithTwoWay/monolith29 | 312 |
| 45 | 29 | monolithTwoWay/monolith30 | 292 |
| 45 | 30 | monolithTwoWay/monolith31 | 274 |
| 45 | 31 | monolithTwoWay/monolith32 | 260 |
| 45 | 32 | monolithTwoWay/monolith33 | 248 |
| 45 | 33 | monolithTwoWay/monolith34 | 234 |
| 45 | 34 | monolithTwoWay/monolith35 | 205 |

### HotA-only content

| content | classic maps containing it | VCMI sample maps containing it |
|---|---:|---:|
| Cove town | 33 | 2212 |
| Factory town | 8 | 2170 |
| Bulwark town | 2 | 2138 |
| Highlands terrain | 34 | 2333 |
| Wasteland terrain | 22 | 2278 |

## Out-of-scope features in classic maps

These are written with defaults and not modelled (task scope). The share is of all classic maps.

Maps using at least one: 329 of 334 (98.5%).

| feature | maps | share |
|---|---:|---:|
| town customization | 278 | 83.2% |
| timed events | 272 | 81.4% |
| seer hut / quest guard contents | 222 | 66.5% |
| event / Pandora contents | 219 | 65.6% |
| quest text (monster messages) | 158 | 47.3% |
| custom placed heroes | 136 | 40.7% |
| special victory | 115 | 34.4% |
| teams | 105 | 31.4% |
| custom heroes (global) | 79 | 23.7% |
| rumors | 67 | 20.1% |
| special loss | 50 | 15.0% |

## Anchor collisions

An anchor collision is two or more objects sharing one anchor tile (bottom-right of the footprint).
Handling (task default): heroes go in a separate list, and any other collision keeps both objects.
The set model needs nothing more. The grid model rasterizes a second anchor layer.

- Classic: 348284 of 1690230 objects (20.61%) share an anchor.
- VCMI sample: 793967 of 11625137 (6.83%). Heroes on an object anchor: 0.

Classic collisions by the kinds of objects involved:

| kinds | objects | share |
|---|---:|---:|
| other | 329138 | 94.5% |
| monster+other | 15538 | 4.5% |
| other+town | 1849 | 0.5% |
| hero+other | 717 | 0.2% |
| hero+town | 704 | 0.2% |
| hero+other+town | 216 | 0.1% |
| monster | 114 | 0.0% |
| hero+monster | 8 | 0.0% |

## Zone statistics (derived zone layer, mapgen/zones.py)

- VCMI maps vs their template (600 maps): major zones (>= 1% of the level's tiles) match the expected free-movement regions exactly in 33.5%, within +-1 in 58.2%; correlation 0.719; mean ratio 1.164 (expected mean 10.98, measured 10.45). Counting every zone of >= 12 tiles, the ratio is 2.118.
- Classic train/val: major zones per map 6.65, all zones 39.89.
- Renders of 20 classic maps: reports/phase0_zones/.
- Decision (H9): zone ids are not diffused. The zone graph serves evaluation, repair and the preference features; layout conditioning uses the 1/8 terrain sketch (the task's fallback).

## Excluded maps

None: every classic map parses, round-trips and loads.
