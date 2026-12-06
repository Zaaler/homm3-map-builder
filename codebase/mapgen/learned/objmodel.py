"""Phase 2 object models: masked discrete diffusion over objects, given terrain/road/river. Needs PyTorch.

Two representations (task Phase 2 compares them):
  GridNet  U-Net over per-tile anchor channels (token A, token B, owner, guard bucket;
           mapgen.learned.objdata grid form). The layout (terrain, road, river) is always given.
  SetNet   transformer over object slots (token, x, y, owner, guard) of a crop plus the crop's
           layout as 4x4 patch tokens (given). Slots are sorted by (y, x); empty slots have token 0.
Both hide each object item with probability t ~ U(0,1) behind MASK and predict it. Grid
imbalance: the "empty" class of the token channels has loss weight 0.1 (EMPTY_WEIGHT). The
weighted loss biases the model toward objects, so `grid_sample` adds log(1/EMPTY_WEIGHT) to the
empty logit to restore calibration. Owner and guard
(and for slots x, y) are scored only where the object exists. Conditions are the Phase 1 ones
(model.CondEmbed: source, players, features, sketch, crop; dropped at 15% each).
"""
import math

import numpy as np

import torch
import torch.nn as nn
import torch.nn.functional as F

from .model import ResBlock, Attention, DiTBlock, CondEmbed, drop_conditions, timestep_embedding, P_DROP  # noqa: F401
from .objdata import N_GUARD, N_OWNER

LAYOUT_CLASSES = (12, 4, 5)


class GridNet(nn.Module):
    def __init__(self, vocab, ch=(96, 192, 256, 256), attn=(False, False, True, True), n_res=2, emb=256):
        super().__init__()
        self.config = dict(kind="grid", vocab=vocab, ch=list(ch), attn=list(attn), n_res=n_res, emb=emb)
        self.classes = (vocab, vocab, N_OWNER, N_GUARD)
        c0 = ch[0]
        self.cond = CondEmbed(emb, c0)               # layout tokens + sketch + global conditions
        self.otok = nn.ModuleList(nn.Embedding(n + 2, c0) for n in self.classes)   # +PAD +MASK
        self.down, self.up = nn.ModuleList(), nn.ModuleList()
        skips, c = [c0], c0
        for i, co in enumerate(ch):
            for _ in range(n_res):
                self.down.append(nn.ModuleList([ResBlock(c, co, emb), Attention(co) if attn[i] else nn.Identity()]))
                c = co
                skips.append(c)
            if i < len(ch) - 1:
                self.down.append(nn.Conv2d(c, c, 3, stride=2, padding=1))
                skips.append(c)
        self.mid = nn.ModuleList([ResBlock(c, c, emb), Attention(c), ResBlock(c, c, emb)])
        for i, co in reversed(list(enumerate(ch))):
            for _ in range(n_res + 1):
                self.up.append(nn.ModuleList([ResBlock(c + skips.pop(), co, emb), Attention(co) if attn[i] else nn.Identity()]))
                c = co
            if i > 0:
                self.up.append(nn.Sequential(nn.Upsample(scale_factor=2, mode="nearest"), nn.Conv2d(c, c, 3, padding=1)))
        self.norm = nn.Sequential(nn.GroupNorm(32, c), nn.SiLU())
        self.heads = nn.ModuleList(nn.Conv2d(c, n, 3 if n < 64 else 1, padding=1 if n < 64 else 0) for n in self.classes)

    def forward(self, tiles, objs, coords, valid, sketch, cond, t):
        h, e = self.cond(tiles, coords, valid, sketch, cond, t)
        h = h + sum(self.otok[i](objs[:, i]) for i in range(4)).permute(0, 3, 1, 2)
        hs = [h]
        for m in self.down:
            h = m[1](m[0](h, e)) if isinstance(m, nn.ModuleList) else m(h)
            hs.append(h)
        h = self.mid[2](self.mid[1](self.mid[0](h, e)), e)
        for m in self.up:
            h = m[1](m[0](torch.cat([h, hs.pop()], 1), e)) if isinstance(m, nn.ModuleList) else m(h)
        h = self.norm(h)
        return [hd(h) for hd in self.heads]


def grid_mask(objs, valid, t, classes):
    B = objs.shape[0]
    hide = (torch.rand(objs.shape, device=objs.device) < t.view(B, 1, 1, 1)) & valid[:, None]
    tok = objs.clone()
    for c, n in enumerate(classes):
        tok[:, c][hide[:, c]] = n + 1        # MASK = n + 1 (PAD = n)
    return tok, hide


EMPTY_WEIGHT = 0.1


def grid_loss(model, b, p_drop=P_DROP, t=None, drop=None, weights=(1.0, 0.5, 0.5, 0.5), empty_weight=EMPTY_WEIGHT):
    objs, valid = b["objs"], b["valid"]
    B = objs.shape[0]
    if t is None:
        t = ((torch.arange(B, device=objs.device) + torch.rand(B, device=objs.device)) / B).clamp(0.02, 1)
    tok, hide = grid_mask(objs, valid, t, model.classes)
    cond, sketch = drop_conditions(b, p_drop, drop)
    logits = model(b["tiles"], tok, b["coords"], valid, sketch, cond, t)
    exists = objs[:, 0] > 0
    per = []
    for c in range(4):
        m = hide[:, c] & (exists if c >= 2 else torch.ones_like(exists))
        if m.any():
            w = None
            if c < 2 and empty_weight != 1.0:   # imbalance: ~70-95% of anchor tiles are empty
                w = torch.ones(model.classes[c], device=objs.device)
                w[0] = empty_weight
            per.append(F.cross_entropy(logits[c].permute(0, 2, 3, 1)[m].float(), objs[:, c][m], weight=w))
        else:
            per.append(logits[c].sum() * 0)
    return sum(w * p for w, p in zip(weights, per)), per


@torch.no_grad()
def grid_sample(model, tiles, valid, coords, sketch, cond, steps=48, temperature=1.0, guidance=1.0, seed=0,
                known=None):
    """tiles [B,3,H,W] given layout; cond: dict of [B] tensors already with drops applied via
    drop_conditions (cond, sketch). known: optional [B,4,H,W] long (-1 = free). Returns [B,4,H,W]."""
    g = torch.Generator(device=tiles.device)
    g.manual_seed(seed)
    B, _, H, W = tiles.shape
    cls = model.classes
    tok = torch.empty(B, 4, H, W, dtype=torch.long, device=tiles.device)
    for c, n in enumerate(cls):
        tok[:, c] = torch.where(valid, torch.full_like(valid, n + 1, dtype=torch.long), torch.full_like(valid, n, dtype=torch.long))
    if known is not None:
        sel = (known >= 0) & valid[:, None]
        tok[sel] = known[sel]
    ucond, usk = None, None
    if guidance != 1.0:
        from .model import all_dropped
        ucond, usk = drop_conditions({"cond": cond, "sketch": sketch}, drop=all_dropped(B, tiles.device))
    for i in range(steps):
        t_now, t_next = 1 - i / steps, 1 - (i + 1) / steps
        hidden = torch.stack([tok[:, c] == n + 1 for c, n in enumerate(cls)], 1)
        if not hidden.any():
            break
        frac = hidden.float().sum((1, 2, 3)) / (valid.sum((1, 2)) * 4).clamp(min=1)
        logits = model(tiles, tok, coords, valid, sketch, cond, frac)
        if guidance != 1.0:
            ul = model(tiles, tok, coords, valid, usk, ucond, frac)
            logits = [u + guidance * (l - u) for l, u in zip(logits, ul)]
        reveal = (torch.rand(hidden.shape, device=tiles.device, generator=g) < (t_now - t_next) / t_now) & hidden
        if i == steps - 1:
            reveal = hidden
        for c, n in enumerate(cls):
            lg = logits[c].float()
            if c < 2 and EMPTY_WEIGHT != 1.0:
                lg[:, 0] += float(np.log(1.0 / EMPTY_WEIGHT))   # undo the loss weighting's prior shift
            p = F.softmax(lg / temperature, 1).permute(0, 2, 3, 1).reshape(-1, n)
            draw = torch.multinomial(p, 1, generator=g).view(B, H, W)
            tok[:, c] = torch.where(reveal[:, c], draw, tok[:, c])
    return torch.where(valid[:, None], tok, torch.zeros_like(tok))   # padding tiles -> empty


# ---- set model ------------------------------------------------------------------------------

class SetNet(nn.Module):
    """Slots: [B,K,5] (token, x, y, owner, guard). Layout crop [B,3,C,C] as 4x4 patch tokens."""

    def __init__(self, vocab, crop=32, slots=768, d=384, depth=12, heads=6, emb=256, patch=4):
        super().__init__()
        self.config = dict(kind="set", vocab=vocab, crop=crop, slots=slots, d=d, depth=depth, heads=heads,
                           emb=emb, patch=patch)
        self.fields = (vocab, crop, crop, N_OWNER, N_GUARD)
        self.cond = CondEmbed(emb, 128)
        self.patchify = nn.Conv2d(128, d, patch, stride=patch)
        self.ppos = nn.Parameter(torch.zeros(1, (crop // patch) ** 2, d))
        self.femb = nn.ModuleList(nn.Embedding(n + 1, d) for n in self.fields)      # +MASK
        self.spos = nn.Parameter(torch.zeros(1, slots, d))
        self.kind = nn.Parameter(torch.zeros(2, d))
        self.blocks = nn.ModuleList(DiTBlock(d, heads, emb) for _ in range(depth))
        self.nf = nn.LayerNorm(d, elementwise_affine=False, eps=1e-6)
        self.heads = nn.ModuleList(nn.Linear(d, n) for n in self.fields)
        nn.init.normal_(self.ppos, std=0.02)
        nn.init.normal_(self.spos, std=0.02)

    def forward(self, tiles, slots, coords, valid, sketch, cond, t):
        h, e = self.cond(tiles, coords, valid, sketch, cond, t)
        ctx = self.patchify(h).flatten(2).transpose(1, 2) + self.ppos + self.kind[0]
        s = sum(self.femb[i](slots[..., i]) for i in range(5)) + self.spos[:, : slots.shape[1]] + self.kind[1]
        x = torch.cat([ctx, s], 1)
        for blk in self.blocks:
            x = blk(x, e)
        x = self.nf(x[:, ctx.shape[1]:])
        return [hd(x) for hd in self.heads]


def set_loss(model, b, p_drop=P_DROP, t=None, drop=None, weights=(1.0, 0.5, 0.5, 0.5, 0.5)):
    slots = b["slots"]
    B = slots.shape[0]
    if t is None:
        t = ((torch.arange(B, device=slots.device) + torch.rand(B, device=slots.device)) / B).clamp(0.02, 1)
    hide = torch.rand(slots.shape, device=slots.device) < t.view(B, 1, 1)
    tok = slots.clone()
    for i, n in enumerate(model.fields):
        tok[..., i][hide[..., i]] = n
    cond, sketch = drop_conditions(b, p_drop, drop)
    logits = model(b["tiles"], tok, b["coords"], b["valid"], sketch, cond, t)
    exists = slots[..., 0] > 0
    per = []
    for i in range(5):
        m = hide[..., i] & (exists if i else torch.ones_like(exists))
        per.append(F.cross_entropy(logits[i].float()[m], slots[..., i][m]) if m.any() else logits[i].sum() * 0)
    return sum(w * p for w, p in zip(weights, per)), per


@torch.no_grad()
def set_sample(model, tiles, coords, valid, sketch, cond, K, steps=48, temperature=1.0, seed=0):
    g = torch.Generator(device=tiles.device)
    g.manual_seed(seed)
    B = tiles.shape[0]
    tok = torch.empty(B, K, 5, dtype=torch.long, device=tiles.device)
    for i, n in enumerate(model.fields):
        tok[..., i] = n
    for st in range(steps):
        t_now, t_next = 1 - st / steps, 1 - (st + 1) / steps
        hidden = torch.stack([tok[..., i] == n for i, n in enumerate(model.fields)], -1)
        if not hidden.any():
            break
        frac = hidden.float().mean((1, 2))
        logits = model(tiles, tok, coords, valid, sketch, cond, frac)
        reveal = (torch.rand(hidden.shape, device=tiles.device, generator=g) < (t_now - t_next) / t_now) & hidden
        if st == steps - 1:
            reveal = hidden
        for i, n in enumerate(model.fields):
            p = F.softmax(logits[i].float() / temperature, -1).reshape(-1, n)
            draw = torch.multinomial(p, 1, generator=g).view(B, K)
            tok[..., i] = torch.where(reveal[..., i], draw, tok[..., i])
    return tok


def build(kind, vocab, **kw):
    return GridNet(vocab, **kw) if kind == "grid" else SetNet(vocab, **kw)


def from_config(cfg):
    cfg = dict(cfg)
    kind = cfg.pop("kind")
    vocab = cfg.pop("vocab")
    if kind == "grid":
        cfg["ch"], cfg["attn"] = tuple(cfg["ch"]), tuple(cfg["attn"])
    return build(kind, vocab, **cfg)
