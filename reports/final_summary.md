# Final summary: learned HoMM3 HotA 1.8.0 map generator

**Pretraining used VCMI random maps** (VCMI 1.7.5 random map generator, 47,991 training maps).
HotA's own random map generator could not be scripted, because desktop GUI automation is not
permitted here (branch B1, H4). The models were fine-tuned on the 270 classic training maps. Test
maps were used once, for the numbers marked "test".

## Gates

| Gate | Result |
|---|---|
| Phase 0: round-trip, load, new content, autotiler | **PASS**: 334/334 classic and 996/996 VCMI maps round-trip and load (L1 + L2) |
| Phase 1: terrain, roads, rivers | **PASS**: fine-tuned 0.319 vs pretrained 1.957 bits per tile on classic val; 32/32 samples load; 0/32 near-copies |
| Phase 2: objects (≥ 50% of generated maps valid after repair) | **PASS**: 16/20 (80%); 0/20 valid before repair; 20/20 load (L1 + L2) |
| Phase 3: contrast check on classic test groups | **8 of 10** statistics move toward the reference group (terrain mix, water, object density pass for both groups) |
| Test loss, final layout model | **0.300 bits per tile** (val 0.319) |
| Playability smoke test | **unknown**: VCMI 1.7.5's headless test-map mode crashes, even on an unmodified classic map (H19) |

The fallback (HotA template generator) was not needed. 20 maps are delivered in
`output/diffusion/` (`MANIFEST.md`):
- every one valid after repair, none a near-copy, all at load level L2;
- all four sizes (36 to 144), with and without underground;
- all 12 factions, including Cove, Factory and Bulwark;
- four sampling modes: unconditional, guidance 2, feature without sketch, inpainting.

They have not been opened in HotA itself (load check L3 dropped with B2, H4).

## What worked

- **Masked diffusion with a DiT backbone, pretrained on random maps, then fine-tuned.** The DiT
  beat the U-Net (0.721 vs 0.826 nats) and is 1.6 times faster. Fine-tuning cuts classic val loss by
  a factor of 6. LoRA and full fine-tuning tie (0.322 vs 0.319).
- **Grid object representation** over a slot set: better on every measure (12.8 vs 14.1 bits per
  object; 5 vs 18 blocked entrances per 100 objects).
- **Repair**: turns 0% valid model output into 70–80% valid maps without breaking load (repairs:
  9–18 per delivered map).
- **Conditioning on references.** Features with the terrain sketch move terrain, water and object
  density toward the references, equally well for test references as for training ones (E3).
- **More classic maps help** (E2): 0.347 → 0.328 → 0.324 bits per tile for 90 / 180 / 270 maps.

## What failed or is weak

- **Generated maps are recognisable.** A classifier separates unconditional maps from classic test
  maps with 82–85% accuracy (classic train vs test: 49–62%). Town count and guard strength are far
  from classic maps (0.30 and 0.28 vs 0.02 and 0.04 for classic train), and the models over-produce
  monsters (4.5x), creature banks, resources and treasure (2–3x).
- **Fine-tuning does not help the object model** (446 classic levels, 2,527-way output). The
  pretrained, full fine-tuned and LoRA models tie within 0.2%.
- **Repair fails on small maps** (3 of 5 at 36x36 in the gate), when a start town is dropped or cut
  off; repair cannot build bridges or add towns.
- **Reference modes stay too close to the source.** Partial noising keeps over 95% of the terrain
  even at 0.75 noise, and the terrain sketch makes every feature-mode map from a training reference a
  near-copy of it. Only sketch-free feature mode makes new maps.
- **Guidance > 1 hurts**: validity 10/12 → 2/12 from guidance 1 to 7, terrain drifts away.
- **Known layout gaps**: too much water (0.31 vs 0.22–0.25), fewer separate land regions (5.9 vs 7.7),
  too few rivers (1.5% vs 2.8%); HotA-only terrain patches almost never generated.
- **More random maps do not help** (E1, fixed 0.75 h pretrain): 0.370 / 0.366 / 0.365 / 0.359 / 0.369
  bits per tile for 2k / 5k / 10k / 20k / all 48k maps, all within the seed spread.

## Branches, fallbacks and compute cuts

- B1 (script HotA's random map generator) and B2 (load maps in the HotA editor, L3) were closed
  because GUI automation is not permitted. Random maps came from VCMI instead (H4).
- Comparisons with one seed (compute): U-Net vs DiT, LoRA vs full fine-tune (layout and objects),
  grid vs set. E1 and E2 use 3 seeds; E3 uses one sampling seed per map, with 8–12 maps per mode.
- E1 and E2 use the layout layers only (task allowance). E1 uses the 30M DiT with 0.75 h pretrains
  and 0.5 h fine-tunes; E2 fine-tunes are capped at 0.75 h.
- E1 ran on a second machine (NVIDIA Thor, user-provided). The whole comparison stays on that
  machine (H29).
- Compute: about 49.5 GPU-hours of the 72 h limit (desktop 31.4, Thor 18.1), including aborted
  runs and evaluation; the 15% reserve was not touched and no run exceeded 7.2 h.

## Three changes most likely to improve results

1. **Calibrate the object model's counts per class.** Count conditioning, or per-class logit
   offsets fitted on classic val, would bring monsters, banks and treasure to classic levels, which
   is the main signature the classifier picks up. Making repair town-aware (keep or re-place start
   towns, bridge water between starts) would fix most remaining invalid maps.
2. **Close the random-to-classic gap in pretraining.** Use HotA's own generator if it can be
   scripted, or give the classic label during pretraining via more classic-like random maps (VCMI
   templates tuned to classic statistics). The object fine-tune overfits at once, so the
   pretraining distribution matters more than fine-tuning.
3. **Make reference conditioning controllable.** Blur or drop out the terrain sketch during
   training, and add a sketch-strength knob at sampling. For remix, re-noise a contiguous region
   rather than scattered tiles, so the model actually redesigns parts of the map instead of
   reconstructing them from their neighbours.

Reports: `phase0_audit.md`, `phase1.md`, `phase2.md`, `phase3.md`, `e1.md`, `e2.md`, `e3.md`.
History of every decision: `brain/archive/hota-diffusion/HISTORY.md` (H1–H33).
