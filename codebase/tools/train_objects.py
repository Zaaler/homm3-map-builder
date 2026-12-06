"""Train a Phase 2 object model (mapgen/learned/objmodel.py): grid or set representation.

    python tools/train_objects.py --run <D>/runs/p2_grid_cmp --kind grid --hours 1.5 --classic-share 0.2
    python tools/train_objects.py --run <D>/runs/p2_set_cmp  --kind set  --hours 1.5 --classic-share 0.2
    # fine-tune: --init <pre>/last.pt --classic-share 0.8 --lr 1e-4 --early-stop 6

Data: `<D>/pack/v2` with obj.npy/attr.npy (tools/pack_objects.py); the layout is always given.
grid: crops of 64 (and whole maps with `--modes`); set: crops of 32 converted to 768 slots.
Validation: fixed classic val / random hold-out batches, loss at mask ratios 0.25-1.0 with source,
players and crop given (features and sketch dropped); `classic_val` drives best.pt / early stop.
GPU-hours are appended to `<D>/runs/compute.jsonl`.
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
from mapgen.learned.objdata import ObjectSet, load_vocab, to_set  # noqa: E402
from mapgen.learned import objmodel as OM  # noqa: E402
from mapgen.learned.model import add_lora  # noqa: E402
from train_layout import ledger  # noqa: E402

DATA = Path.home() / "homm3-data"
EVAL_T = (0.25, 0.5, 0.75, 1.0)


def to_dev(b, device):
    keys = [k for k in ("tiles", "objs", "slots", "valid", "coords", "sketch") if k in b]
    out = {k: torch.as_tensor(b[k]).to(device, non_blocking=True) for k in keys}
    out["cond"] = {k: torch.as_tensor(v).to(device) for k, v in b["cond"].items()}
    return out


def setify(b, K):
    slots, lost = zip(*[to_set(o, v, K) for o, v in zip(b["objs"], b["valid"])])
    b = dict(b)
    b["slots"] = np.stack(slots)
    b["lost"] = int(sum(lost))
    del b["objs"]
    return b


def batches(sets, shares, modes, mode_p, B, kind, K, seed, q, stop):
    rng = np.random.default_rng(seed)
    while not stop.is_set():
        s = sets[int(rng.choice(len(sets), p=shares))]
        if kind == "set":
            b = setify(s.batch_items(rng.choice(len(s), B, p=s.weights()), 32, rng), K)
        else:
            b = s.batch(B, rng, modes[int(rng.choice(len(modes), p=mode_p))])
        q.put(b)


def make_val(data, kind, K, n=48, seed=1):
    out = {}
    for name, src in (("classic", ["classic"]), ("random", ["vcmi"])):
        vs = ObjectSet(data, "val", sources=src)
        rng = np.random.default_rng(seed)
        C = 32 if kind == "set" else 64
        b = vs.batch_items(rng.choice(len(vs), n, p=vs.weights()), C, rng)
        out[name] = setify(b, K) if kind == "set" else b
    return out


@torch.no_grad()
def evaluate(model, val, kind, device, bs=8):
    with torch.random.fork_rng(devices=[torch.cuda.current_device()]):
        torch.manual_seed(0)
        model.eval()
        res = {}
        lossf = OM.set_loss if kind == "set" else OM.grid_loss
        for name, b in val.items():
            n = len(b["tiles"])
            tot, per = 0.0, None
            for i in range(0, n, bs):
                sb = to_dev({k: (v[i:i + bs] if k != "cond" else {kk: vv[i:i + bs] for kk, vv in v.items()})
                             for k, v in b.items() if k != "lost"}, device)
                B = len(sb["tiles"])
                drop = {k: torch.ones(B, dtype=torch.bool, device=device) for k in ("features", "sketch")}
                for t in EVAL_T:
                    with torch.autocast("cuda", dtype=torch.float16):
                        l, pc = lossf(model, sb, t=torch.full((B,), t, device=device), drop=drop)
                    w = B / n / len(EVAL_T)
                    tot += l.item() * w
                    pv = np.array([x.item() for x in pc]) * w
                    per = pv if per is None else per + pv
            res[f"{name}_val"] = round(tot, 4)
            res[f"{name}_val/ch"] = [round(x, 4) for x in per]
        model.train()
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--data", default=str(DATA / "pack" / "v2"))
    ap.add_argument("--kind", default="grid", choices=("grid", "set"))
    ap.add_argument("--classic-share", type=float, default=0.0)
    ap.add_argument("--classic-ids")
    ap.add_argument("--hours", type=float, required=True)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--slots", type=int, default=768)
    ap.add_argument("--modes", default="crop64:0.6,crop96:0.2,full:0.2")
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--warmup", type=int, default=1000)
    ap.add_argument("--ema", type=float, default=0.999)
    ap.add_argument("--init")
    ap.add_argument("--lora", type=int, default=0)
    ap.add_argument("--early-stop", type=int, default=0)
    ap.add_argument("--eval-every", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--select", default="classic_val", choices=("classic_val", "random_val"))
    ap.add_argument("--cosine", type=float, default=0.0, help="cosine-decay lr over --hours to this fraction (0 = constant)")
    a = ap.parse_args()
    run = Path(a.run)
    run.mkdir(parents=True, exist_ok=True)
    device = "cuda"
    torch.manual_seed(a.seed)
    torch.backends.cudnn.benchmark = True
    torch.cuda.set_per_process_memory_fraction(float(os.environ.get("MAPGEN_GPU_FRACTION", "0.8")))   # H18
    V = load_vocab().size
    cids = set(Path(a.classic_ids).read_text().split()) if a.classic_ids else None
    sets, shares = [], []
    if a.classic_share < 1:
        sets.append(ObjectSet(a.data, "train", sources=["vcmi", "hota"]))
        shares.append(1 - a.classic_share)
    if a.classic_share > 0:
        sets.append(ObjectSet(a.data, "train", sources=["classic"], ids=cids))
        shares.append(a.classic_share)
    modes, mode_p = zip(*[(m.split(":")[0], float(m.split(":")[1])) for m in a.modes.split(",")])
    mode_p = np.array(mode_p) / sum(mode_p)
    val = make_val(a.data, a.kind, a.slots)

    last = run / "last.pt"
    step, best, bad, lora = 0, float("inf"), 0, a.lora
    ck = None
    if last.exists():
        ck = torch.load(last, map_location=device, weights_only=False)
        model = OM.from_config(ck["config"]).to(device)
        lora = ck.get("lora", 0)
        if lora:
            add_lora(model, lora)
            model.to(device)
        model.load_state_dict(ck["model"])
        step, best, bad = ck["step"], ck.get("best", best), ck.get("bad", 0)
    elif a.init:
        ik = torch.load(a.init, map_location=device, weights_only=False)
        model = OM.from_config(ik["config"]).to(device)
        model.load_state_dict(ik["ema"])
        if a.lora:
            add_lora(model, a.lora)
            model.to(device)
    else:
        kw = {"slots": a.slots} if a.kind == "set" else {}
        model = OM.build(a.kind, V, **kw).to(device)
    kind = model.config["kind"]
    ema = copy.deepcopy(model).requires_grad_(False)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, betas=(0.9, 0.99), weight_decay=0.01, fused=True)
    if ck is not None:
        ema.load_state_dict(ck["ema"])
        opt.load_state_dict(ck["opt"])
    scaler = torch.amp.GradScaler()
    n_par = sum(p.numel() for p in model.parameters())
    (run / "config.json").write_text(json.dumps(dict(vars(a), params=n_par, model=model.config), indent=1))
    print(f"{kind} {n_par / 1e6:.1f} M params; vocab {V}; train levels " + ", ".join(str(len(s)) for s in sets), flush=True)
    q, stop = queue.Queue(maxsize=8), threading.Event()
    for i in range(3):
        threading.Thread(target=batches, args=(sets, shares, modes, mode_p, a.batch, kind, a.slots,
                                               a.seed * 100 + i + step, q, stop), daemon=True).start()
    lossf = OM.set_loss if kind == "set" else OM.grid_loss
    log = open(run / "log.jsonl", "a", encoding="utf-8")
    t_start, t0 = time.time(), time.time()
    acc, acc_n, lost = None, 0, 0

    def save(path):
        torch.save({"model": model.state_dict(), "ema": ema.state_dict(), "opt": opt.state_dict(), "step": step,
                    "config": model.config, "lora": lora, "best": best, "bad": bad}, path)
    stopped = "budget"
    try:
        while (time.time() - t_start) / 3600 < a.hours:
            raw = q.get()
            lost += raw.get("lost", 0)
            b = to_dev({k: v for k, v in raw.items() if k != "lost"}, device)
            lr = a.lr * min(1.0, (step + 1) / a.warmup)
            if a.cosine:
                frac = min(1.0, (time.time() - t_start) / 3600 / a.hours)
                lr *= a.cosine + (1 - a.cosine) * 0.5 * (1 + math.cos(math.pi * frac))
            for gp in opt.param_groups:
                gp["lr"] = lr
            with torch.autocast("cuda", dtype=torch.float16):
                loss, per = lossf(model, b)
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
            v = np.array([loss.item()] + [x.item() for x in per])
            acc = v if acc is None else acc + v
            acc_n += 1
            if step % 100 == 0:
                rec = {"step": step, "loss": round(acc[0] / acc_n, 4), "ch": [round(x / acc_n, 4) for x in acc[1:]],
                       "it_s": round(100 / (time.time() - t0), 2), "mem_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
                       "hours": round((time.time() - t_start) / 3600, 3), "slots_lost": lost}
                acc, acc_n, t0 = None, 0, time.time()
                if step % a.eval_every == 0:
                    rec["val"] = evaluate(ema, val, kind, device)
                    cv = rec["val"][a.select]
                    if cv < best:
                        best, bad = cv, 0
                        save(run / "best.pt")
                    else:
                        bad += 1
                    save(last)
                log.write(json.dumps(rec) + "\n")
                log.flush()
                print(json.dumps({k: v for k, v in rec.items() if k != "val"}) +
                      (" val " + json.dumps({k: v for k, v in rec["val"].items() if "/" not in k}) if "val" in rec else ""),
                      flush=True)
                if a.early_stop and bad >= a.early_stop:
                    stopped = "early stop"
                    break
    finally:
        stop.set()
        rec = {"step": step, "final": True, "stopped": stopped, "val": evaluate(ema, val, kind, device)}
        if rec["val"][a.select] < best:
            best, bad = rec["val"][a.select], 0
            save(run / "best.pt")
        save(last)
        log.write(json.dumps(rec) + "\n")
        log.close()
        ledger(run, (time.time() - t_start) / 3600, "train", f"{kind} steps={step} stopped={stopped}")
    print(f"done at step {step} ({stopped}); best {a.select} {best}")


if __name__ == "__main__":
    main()
