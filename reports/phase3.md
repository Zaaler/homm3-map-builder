# Phase 3: preference input

Pretraining used VCMI random maps (VCMI 1.7.5 random map generator). Both models (layout and
objects) were then fine-tuned on the classic training maps; Phases 1 and 2 describe them.

**Contrast check on the classic test maps: 8 of 10 statistics pass.** This is the task's check, run
once with the final models. It was first run on the classic validation maps (7 of 10) to check the
pipeline. Nothing was tuned or selected on the test result.

## The tool

`codebase/tools/prefgen.py` takes one or more reference `.h3m` files and writes N maps:

- **feature** (default): the feature vector of the references (terrain mix, water, roads, objects,
  towns, guards, ...) is averaged, or with `--per-map` one reference is drawn for each output map.
  The 1/8 terrain sketch of the drawn reference is also given. Generation uses the "classic" label.
  Zone-graph statistics of the references and of the outputs are written to each map's log for
  comparison; the models take no zone input.
- **remix**: partial noising of one reference: a fraction `--noise` (default 0.5) of its tiles is
  regenerated, the rest is kept.
- **inpaint**: everything within `--radius` (default 12) tiles of each player's town is kept, and
  the rest of the map is generated.

Size, underground level, players and factions can be set; they default to the reference's values.
Every map goes through faction reassignment, repair and the writer.

```
python tools/prefgen.py "Some Map.h3m" --out out_dir --n 4
python tools/prefgen.py a.h3m b.h3m c.h3m --out out_dir --n 8 --per-map --factions 9,10,11
python tools/prefgen.py a.h3m --out out_dir --mode remix --noise 0.25
```

## Contrast check

`tools/contrast_check.py --split test`. The two groups are the 8 test maps with the most water
(water share 0.30–0.47) and the 8 with the least (all 0.00). For each group, prefgen (feature mode,
one reference per output map) writes 8 maps. A statistic passes for a group when the mean of its
generated maps is closer to its own group's mean than to the other group's. Distances are in
feature units (L1 of shares for the terrain mix).

| Statistic | landlocked: to own / to other | pass | water-heavy: to own / to other | pass |
|---|---|---|---|---|
| Terrain mix | 0.401 / 0.906 | yes | 0.218 / 0.821 | yes |
| Water share | 0.000 / 0.391 | yes | 0.018 / 0.373 | yes |
| Object density | 0.259 / 1.427 | yes | 0.085 / 1.601 | yes |
| Town count | 0.071 / 0.313 | yes | 0.121 / 0.120 | **no** (a tie) |
| Guard strength | 0.318 / 0.271 | **no** | 0.300 / 0.347 | yes |

Terrain, water and object density follow the references clearly. Town count and guard strength
do not: the two groups differ little on these, and the generated values sit between them. Guards
are drawn by the object model and adjusted by the repair pass rather than read from the features.

On the validation maps (the pipeline check), the same 10 statistics gave 7 passes: object density
and guard strength failed for the landlocked group, and town count failed for the water-heavy group.

Validity of the generated maps after repair: 8 of 16 on test, 10 of 16 on validation. The test
references include three 252x252 maps, which are generated with sliding windows (labelled
"extrapolated" in the logs). This is lower than the unconditional gate (16 of 20) and is a known gap.

Outputs: `<D>/eval/contrast_test/` (maps, logs, `contrast.json`), `<D>/eval/contrast_val/`.
