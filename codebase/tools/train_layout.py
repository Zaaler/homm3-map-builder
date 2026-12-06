"""Train the Phase 1 layout diffusion model (mapgen/learned/model.py). Needs PyTorch + CUDA.

    # pretrain on random maps (VCMI + the 4 HotA random maps)
    python tools/train_layout.py --run <D>/runs/p1_unet_pre --kind unet --hours 2
    # fine-tune on classic maps, 20% random per batch, LoRA (default) or full low-LR
    python tools/train_layout.py --run <D>/runs/p1_unet_ft --init <D>/runs/p1_unet_pre/last.pt \
        --classic-share 0.8 --lora 16 --lr 5e-4 --hours 0.5 --early-stop 6

Data: `<D>/pack/v2` (tools/pack_layout.py). Batches mix crops of 64 and 96 with whole maps of one
size bucket (`--modes`). Conditions are dropped at 15% each (model.P_DROP).
Validation: fixed batches from classic val and the random hold-out (crop 64 and whole maps),
loss at mask ratios 0.25/0.5/0.75/1.0 with source, players and crop given, features and sketch
dropped. The mean over ratios and modes is `classic_val` / `random_val`; fine-tuning keeps
`best.pt` on `classic_val` and stops after `--early-stop` evaluations without improvement.
The run folder gets config.json, log.jsonl, last.pt (resumes), best.pt, samples/*.png. Every run
appends its GPU-hours to `<D>/runs/compute.jsonl` (the task's compute ledger).
"""
import argparse
import copy
import json
import math
import os
import queue
import sys
import threading
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
from mapgen.learned.data import LayoutSet  # noqa: E402
from mapgen.learned import model as M  # noqa: E402

DATA = Path.home() / "homm3-data"
EVAL_T = (0.25, 0.5, 0.75, 1.0)
EVAL_DROP = ("features", "sketch")
TERRAIN_RGB = np.array([(82, 56, 8), (222, 207, 140), (0, 65, 0), (181, 199, 198), (74, 132, 107),
                        (132, 113, 49), (132, 48, 0), (74, 74, 74), (8, 82, 148), (0, 0, 0),
                        (52, 100, 52), (156, 103, 41), (255, 0, 255), (255, 0, 255), (255, 0, 255)], np.uint8)


def draw_layout(tiles, scale=3):
    from PIL import Image
    t = np.asarray(tiles)
    img = TERRAIN_RGB[np.minimum(t[0], 14)].copy()
    img[t[2] > 0] = (40, 120, 255)
    img[t[1] > 0] = (200, 170, 120)
    im = Image.fromarray(img, "RGB")
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def sheet(images, cols, path):
    from PIL import Image
    W = max(i.width for i in images)
    Hh = max(i.height for i in images)
    rows = -(-len(images) // cols)
    s = Image.new("RGB", (cols * (W + 4), rows * (Hh + 4)), (255, 255, 255))
    for i, im in enumerate(images):
        s.paste(im, ((i % cols) * (W + 4), (i // cols) * (Hh + 4)))
    s.save(path)


def batches(sets, shares, modes, mode_p, B, seed, q, stop):
    rng = np.random.default_rng(seed)
    while not stop.is_set():
        mode = modes[int(rng.choice(len(modes), p=mode_p))]
        # one source per batch keeps whole-map batches to one size; shares hold over many steps
        s = sets[int(rng.choice(len(sets), p=shares))]
        q.put(s.batch(B, rng, mode))


def make_val(data, n=96, seed=1):
    out = {}
    for name, kw in (("classic", dict(split="val", sources=["classic"])),
                     ("random", dict(split="val", sources=["vcmi"]))):
        try:
            vs = LayoutSet(data, **kw)
        except ValueError:
            continue
        rng = np.random.default_rng(seed)
        out[f"{name}/crop64"] = vs.batch_items(rng.choice(len(vs), n, p=vs.weights()), 64, rng, aug=False)
        # whole maps: every size bucket present, 8 levels each
        for S, idx in sorted(vs.by_size.items()):
            pick = rng.choice(idx, min(8, len(idx)), replace=False)
            out[f"{name}/full{S}"] = vs.batch_items(pick, -(-S // 8) * 8, rng, aug=False, whole=True)
    return out


@torch.no_grad()
def evaluate(model, val, device, bs=16):
    with torch.random.fork_rng(devices=[torch.cuda.current_device()]):
        torch.manual_seed(0)
        model.eval()
        res = {}
        for key, b in val.items():
            n = len(b["tiles"])
            tot = np.zeros(len(EVAL_T))
            per = np.zeros(M.N_CH)
            for i in range(0, n, bs):
                sb = M.to_device({k: (v[i:i + bs] if k != "cond" else {kk: vv[i:i + bs] for kk, vv in v.items()})
                                  for k, v in b.items()}, device)
                B = len(sb["tiles"])
                drop = {k: torch.ones(B, dtype=torch.bool, device=device) for k in EVAL_DROP}
                for j, t in enumerate(EVAL_T):
                    with torch.autocast("cuda", dtype=torch.float16):
                        l, pc = M.loss_fn(model, sb, t=torch.full((B,), t, device=device), drop=drop)
                    tot[j] += l.item() * B / n
                    per += np.array([x.item() for x in pc]) * B / n / len(EVAL_T)
            res[key] = round(float(tot.mean()), 4)
            res[key + "/ch"] = [round(x, 4) for x in per]
        model.train()
    for src in ("classic", "random"):
        ks = [k for k in res if k.startswith(src + "/") and "/ch" not in k]
        if ks:
            crop = [res[k] for k in ks if "crop" in k]
            full = [res[k] for k in ks if "full" in k]
            res[f"{src}_val"] = round(float(np.mean(crop + [np.mean(full)] if full else crop)), 4)
    return res


def ledger(run, hours, kind, note):
    p = DATA / "runs" / "compute.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps({"run": str(run), "gpu_hours": round(hours, 4), "kind": kind, "note": note,
                            "time": time.strftime("%Y-%m-%d %H:%M")}) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--data", default=str(DATA / "pack" / "v2"))
    ap.add_argument("--kind", default="unet", choices=("unet", "dit"))
    ap.add_argument("--classic-share", type=float, default=0.0)
    ap.add_argument("--random-ids", help="file with random map ids to train on (Experiment 1 tiers)")
    ap.add_argument("--classic-ids", help="file with classic map ids to train on (Experiment 2)")
    ap.add_argument("--steps", type=int, default=10 ** 9)
    ap.add_argument("--hours", type=float, required=True, help="wall-clock training budget (GPU-hours)")
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--modes", default="crop64:0.4,crop96:0.3,full:0.3")
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--warmup", type=int, default=1000)
    ap.add_argument("--ema", type=float, default=0.999)
    ap.add_argument("--init", help="checkpoint to start from (fine-tuning; EMA weights)")
    ap.add_argument("--lora", type=int, default=0, help="LoRA rank (0 = full fine-tuning)")
    ap.add_argument("--early-stop", type=int, default=0, help="stop after N evals without gain in --select")
    ap.add_argument("--eval-every", type=int, default=2000)
    ap.add_argument("--sample-every", type=int, default=10000)
    ap.add_argument("--channels-only", default="", help="P1a: e.g. 'terrain,road' (others always masked out)")
    ap.add_argument("--sizes", default="", help="restrict training levels to these sizes, e.g. 72")
    ap.add_argument("--surface-only", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--arch", default="", help="json overrides of the backbone config")
    ap.add_argument("--select", default="classic_val", choices=("classic_val", "random_val"),
                    help="validation metric for best.pt and early stopping (random_val for pretraining)")
    ap.add_argument("--cosine", type=float, default=0.0,
                    help="cosine-decay the learning rate over the --hours budget to this fraction of --lr (0 = constant)")
    a = ap.parse_args()

    run = Path(a.run)
    (run / "samples").mkdir(parents=True, exist_ok=True)
    device = "cuda"
    torch.manual_seed(a.seed)
    torch.backends.cudnn.benchmark = True
    # 8 GB card shared with the desktop: cap the caching allocator so it frees cache instead of
    # spilling into Windows shared memory (seen once as a ~10x slowdown, H18)
    torch.cuda.set_per_process_memory_fraction(float(os.environ.get("MAPGEN_GPU_FRACTION", "0.8")))
    sizes = [int(s) for s in a.sizes.split(",")] if a.sizes else None
    levels = [0] if a.surface_only else None
    rids = {x.strip() for x in Path(a.random_ids).read_text(encoding='utf-8').splitlines() if x.strip()} if a.random_ids else None
    cids = {x.strip() for x in Path(a.classic_ids).read_text(encoding='utf-8').splitlines() if x.strip()} if a.classic_ids else None

    sets, shares = [], []
    if a.classic_share < 1:
        sets.append(LayoutSet(a.data, "train", sources=["vcmi", "hota"], sizes=sizes, levels=levels, ids=rids))
        shares.append(1 - a.classic_share)
    if a.classic_share > 0:
        sets.append(LayoutSet(a.data, "train", sources=["classic"], sizes=sizes, levels=levels, ids=cids))
        shares.append(a.classic_share)
    modes, mode_p = zip(*[(m.split(":")[0], float(m.split(":")[1])) for m in a.modes.split(",")])
    mode_p = np.array(mode_p) / sum(mode_p)
    val = make_val(a.data)
    if sizes or levels:
        val = {k: v for k, v in val.items() if "full" not in k or (sizes and int(k.split("full")[1]) in sizes)}

    step, best, bad = 0, float("inf"), 0
    last = run / "last.pt"
    arch = json.loads(a.arch) if a.arch else {}
    if last.exists():
        ck = torch.load(last, map_location=device, weights_only=False)
        model = M.from_config(ck["config"]).to(device)
        if ck.get("lora"):
            M.add_lora(model, ck["lora"])
        model.load_state_dict(ck["model"])
        step, best, bad = ck["step"], ck.get("best", best), ck.get("bad", 0)
        print(f"resumed {last} at step {step}")
    elif a.init:
        ck = torch.load(a.init, map_location=device, weights_only=False)
        model = M.from_config(ck["config"]).to(device)
        model.load_state_dict(ck["ema"])
        if a.lora:
            M.add_lora(model, a.lora)
            model.to(device)
        print(f"initialised from {a.init} (EMA weights, step {ck['step']}); lora {a.lora}")
        ck = None
    else:
        model = M.build(a.kind, **arch).to(device)
        ck = None
    ema = copy.deepcopy(model).requires_grad_(False)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, betas=(0.9, 0.99), weight_decay=0.01, fused=True)
    if ck is not None:
        ema.load_state_dict(ck["ema"])
        opt.load_state_dict(ck["opt"])
    scaler = torch.amp.GradScaler()
    n_par = sum(p.numel() for p in model.parameters())
    n_tr = sum(p.numel() for p in params)
    ch_only = [M_CH for M_CH in a.channels_only.split(",") if M_CH]
    (run / "config.json").write_text(json.dumps(dict(vars(a), params=n_par, trainable=n_tr, model=model.config), indent=1))
    print(f"model {model.config['kind']} {n_par / 1e6:.1f} M params ({n_tr / 1e6:.2f} M trainable); train levels: " +
          ", ".join(f"{len(s)} ({sh:.0%})" for s, sh in zip(sets, shares)), flush=True)

    q, stop = queue.Queue(maxsize=8), threading.Event()
    workers = [threading.Thread(target=batches, args=(sets, shares, modes, mode_p, a.batch, a.seed * 100 + i + step, q, stop),
                                daemon=True) for i in range(3)]
    for w in workers:
        w.start()
    log = open(run / "log.jsonl", "a", encoding="utf-8")
    from mapgen.learned.data import CHANNELS
    keep_ch = [CHANNELS.index(c) for c in ch_only] if ch_only else None
    t_start = time.time()
    t0, acc, acc_n = time.time(), np.zeros(1 + M.N_CH), 0

    def save(path):
        torch.save({"model": model.state_dict(), "ema": ema.state_dict(), "opt": opt.state_dict(), "step": step,
                    "config": model.config, "lora": a.lora if a.lora else ck_lora, "best": best, "bad": bad}, path)
    ck_lora = 0
    if last.exists():
        ck_lora = torch.load(last, map_location="cpu", weights_only=False).get("lora", 0)
    stopped = "budget"
    try:
        while step < a.steps:
            if (time.time() - t_start) / 3600 >= a.hours:
                break
            b = M.to_device(q.get(), device)
            if keep_ch is not None:  # P1a: unused channels set to "none" everywhere, not scored
                for c in range(M.N_CH):
                    if c not in keep_ch:
                        b["tiles"][:, c] = 0
            lr = a.lr * min(1.0, (step + 1) / a.warmup)
            if a.cosine:
                frac = min(1.0, (time.time() - t_start) / 3600 / a.hours)
                lr *= a.cosine + (1 - a.cosine) * 0.5 * (1 + math.cos(math.pi * frac))
            for gp in opt.param_groups:
                gp["lr"] = lr
            with torch.autocast("cuda", dtype=torch.float16):
                if keep_ch is not None:
                    loss, per = _loss_subset(model, b, keep_ch)
                else:
                    loss, per = M.loss_fn(model, b)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(opt)
            scaler.update()
            with torch.no_grad():
                for pe, pm in zip(ema.parameters(), model.parameters()):
                    if pm.requires_grad:
                        pe.lerp_(pm, 1 - a.ema)
            step += 1
            acc += np.array([loss.item()] + [x.item() for x in per])
            acc_n += 1
            if step % 100 == 0:
                el = time.time() - t0
                rec = {"step": step, "loss": round(acc[0] / acc_n, 4), "ch": [round(x / acc_n, 4) for x in acc[1:]],
                       "lr": lr, "it_s": round(100 / el, 2), "mem_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
                       "hours": round((time.time() - t_start) / 3600, 3)}
                acc, acc_n, t0 = np.zeros(1 + M.N_CH), 0, time.time()
                if step % a.eval_every == 0:
                    rec["val"] = evaluate(ema, val, device)
                    cv = rec["val"].get(a.select)
                    if cv is not None and cv < best:
                        best, bad = cv, 0
                        save(run / "best.pt")
                    elif cv is not None:
                        bad += 1
                    save(last)
                log.write(json.dumps(rec) + "\n")
                log.flush()
                print(json.dumps({k: v for k, v in rec.items() if k != "val"}) +
                      (" val " + json.dumps({k: v for k, v in rec["val"].items() if k.endswith("_val")}) if "val" in rec else ""),
                      flush=True)
                if a.early_stop and bad >= a.early_stop:
                    stopped = "early stop"
                    break
            if step % a.sample_every == 0:
                draw_samples(ema, run / "samples" / f"step_{step:07d}.png", device, step, a.kind)
    finally:
        stop.set()
        rec = {"step": step, "final": True, "stopped": stopped, "val": evaluate(ema, val, device)}
        cv = rec["val"].get(a.select)
        if cv is not None and cv < best:
            best, bad = cv, 0
            save(run / "best.pt")
        save(last)
        log.write(json.dumps(rec) + "\n")
        log.close()
        hours = (time.time() - t_start) / 3600
        ledger(run, hours, "train", f"{model.config['kind']} steps={step} stopped={stopped}")
        draw_samples(ema, run / "samples" / f"final_{step:07d}.png", device, step, a.kind)
    print(f"done at step {step} ({stopped}); best {a.select} {best}; {last}")


def _loss_subset(model, b, keep):
    tot, per = M.loss_fn(model, b)
    sub = [per[c] if c in keep else per[c] * 0 for c in range(M.N_CH)]
    return sum(sub), sub


def draw_samples(model, path, device, step, kind):
    model.eval()
    ims = []
    for src in (1, 0):
        out = M.sample(model, 72, source=src, steps=48, batch=3, device=device, seed=step + src)
        ims += [draw_layout(o.cpu().numpy(), 3) for o in out]
    model.train()
    sheet(ims, 3, path)


if __name__ == "__main__":
    main()
