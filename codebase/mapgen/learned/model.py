"""Masked (absorbing-state) discrete diffusion for Phase 1 layers (terrain, road, river). Needs PyTorch.

Training hides each on-map (channel, tile) independently with probability t ~ U(0, 1) behind a MASK
token and the network predicts the hidden values (cross-entropy on hidden items only). Sampling
starts fully hidden and reveals items step by step; fixed items (inpainting) stay fixed.

Conditions (each dropped independently with probability p_drop = 0.15 during training, and all
together with probability 0.10 so the fully unconditional input used by guidance is common, H15):
  source (vcmi / classic / hota), players, feature vector (mapgen.features), 1/8 terrain sketch
  (per tile), crop (crop side / map side; with the per-tile map coordinates this gives crop
  position and size). Always given: underground, map size, per-tile coordinates and on-map flag.

Backbones (`build(kind)`):
  unet  fully convolutional U-Net, attention at the two coarsest levels; side divisible by 8.
  dit   transformer on 4x4 patches with adaLN-zero blocks; position from the per-tile map
        coordinates (no fixed grid, so any size); side divisible by 4.
`add_lora(model, r)` wraps every Linear/Conv2d inside the blocks with a low-rank update and
freezes the rest (fine-tuning default).
"""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F

from .data import CLASSES, N_FEAT

N_CH = len(CLASSES)
PAD = list(CLASSES)               # token index for off-map tiles, per channel
MASK = [c + 1 for c in CLASSES]   # token index for hidden items, per channel
NULL = {"source": 3, "players": 9, "sketch": 13}   # dropped-condition tokens
SKETCH_PAD = 12
P_DROP = 0.15
P_DROP_ALL = 0.10   # extra: all droppable conditions dropped together (else seen at 0.15^5 only)
DROPPABLE = ("source", "players", "features", "sketch", "crop")


def timestep_embedding(t, dim):
    half = dim // 2
    freqs = torch.exp(-math.log(10000) * torch.arange(half, device=t.device) / half)
    a = t[:, None].float() * 1000 * freqs[None]
    return torch.cat([a.sin(), a.cos()], 1)


class CondEmbed(nn.Module):
    """Global conditions -> one embedding vector; per-tile inputs -> a feature map of width c0."""

    def __init__(self, emb, c0):
        super().__init__()
        self.t_mlp = nn.Sequential(nn.Linear(emb, emb), nn.SiLU(), nn.Linear(emb, emb))
        self.src = nn.Embedding(4, emb)
        self.players = nn.Embedding(10, emb)
        self.ug = nn.Embedding(2, emb)
        self.size = nn.Sequential(nn.Linear(1, emb), nn.SiLU(), nn.Linear(emb, emb))
        self.crop = nn.Sequential(nn.Linear(2, emb), nn.SiLU(), nn.Linear(emb, emb))
        self.feat = nn.Sequential(nn.Linear(N_FEAT + 1, emb), nn.SiLU(), nn.Linear(emb, emb))
        self.tok = nn.ModuleList(nn.Embedding(n + 2, c0) for n in CLASSES)
        self.sketch = nn.Embedding(14, c0)
        self.pos = nn.Conv2d(3, c0, 1)
        self.emb = emb

    def forward(self, tokens, coords, valid, sketch, cond, t):
        c = cond
        e = (self.t_mlp(timestep_embedding(t, self.emb)) + self.src(c["source"]) + self.players(c["players"])
             + self.ug(c["underground"]) + self.size(c["size"][:, None].float())
             + self.crop(torch.stack([c["crop"].float(), c["crop_on"].float()], 1))
             + self.feat(torch.cat([c["features"].float(), c["features_on"][:, None].float()], 1)))
        h = sum(self.tok[i](tokens[:, i]) for i in range(N_CH)) + self.sketch(sketch)
        h = h.permute(0, 3, 1, 2) + self.pos(torch.cat([coords, valid[:, None].float()], 1))
        return h, e


class ResBlock(nn.Module):
    def __init__(self, cin, cout, emb, dropout=0.0):
        super().__init__()
        self.n1, self.c1 = nn.GroupNorm(32, cin), nn.Conv2d(cin, cout, 3, padding=1)
        self.film = nn.Linear(emb, 2 * cout)
        self.n2, self.c2 = nn.GroupNorm(32, cout), nn.Conv2d(cout, cout, 3, padding=1)
        self.drop = nn.Dropout(dropout)
        self.skip = nn.Conv2d(cin, cout, 1) if cin != cout else nn.Identity()
        nn.init.zeros_(self.c2.weight)
        nn.init.zeros_(self.c2.bias)

    def forward(self, x, e):
        h = self.c1(F.silu(self.n1(x)))
        s, b = self.film(F.silu(e))[:, :, None, None].chunk(2, 1)
        h = self.n2(h) * (1 + s) + b
        h = self.c2(self.drop(F.silu(h)))
        return h + self.skip(x)


class Attention(nn.Module):
    def __init__(self, ch, heads=4):
        super().__init__()
        self.heads = heads
        self.norm, self.qkv, self.out = nn.GroupNorm(32, ch), nn.Conv2d(ch, 3 * ch, 1), nn.Conv2d(ch, ch, 1)
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.out.bias)

    def forward(self, x):
        B, C, H, W = x.shape
        q, k, v = self.qkv(self.norm(x)).reshape(B, 3, self.heads, C // self.heads, H * W).transpose(-1, -2).unbind(1)
        h = F.scaled_dot_product_attention(q, k, v)
        return x + self.out(h.transpose(-1, -2).reshape(B, C, H, W))


class UNet(nn.Module):
    def __init__(self, ch=(64, 128, 256, 256), attn=(False, False, True, True), n_res=2, emb=256, dropout=0.0):
        super().__init__()
        self.config = dict(kind="unet", ch=list(ch), attn=list(attn), n_res=n_res, emb=emb, dropout=dropout)
        c0 = ch[0]
        self.cond = CondEmbed(emb, c0)
        self.down, self.up = nn.ModuleList(), nn.ModuleList()
        skips, c = [c0], c0
        for i, co in enumerate(ch):
            for _ in range(n_res):
                self.down.append(nn.ModuleList([ResBlock(c, co, emb, dropout), Attention(co) if attn[i] else nn.Identity()]))
                c = co
                skips.append(c)
            if i < len(ch) - 1:
                self.down.append(nn.Conv2d(c, c, 3, stride=2, padding=1))
                skips.append(c)
        self.mid = nn.ModuleList([ResBlock(c, c, emb, dropout), Attention(c), ResBlock(c, c, emb, dropout)])
        for i, co in reversed(list(enumerate(ch))):
            for _ in range(n_res + 1):
                self.up.append(nn.ModuleList([ResBlock(c + skips.pop(), co, emb, dropout),
                                              Attention(co) if attn[i] else nn.Identity()]))
                c = co
            if i > 0:
                self.up.append(nn.Sequential(nn.Upsample(scale_factor=2, mode="nearest"), nn.Conv2d(c, c, 3, padding=1)))
        self.out = nn.Sequential(nn.GroupNorm(32, c), nn.SiLU(), nn.Conv2d(c, sum(CLASSES), 3, padding=1))

    def forward(self, tokens, coords, valid, sketch, cond, t):
        h, e = self.cond(tokens, coords, valid, sketch, cond, t)
        hs = [h]
        for m in self.down:
            h = m[1](m[0](h, e)) if isinstance(m, nn.ModuleList) else m(h)
            hs.append(h)
        h = self.mid[2](self.mid[1](self.mid[0](h, e)), e)
        for m in self.up:
            h = m[1](m[0](torch.cat([h, hs.pop()], 1), e)) if isinstance(m, nn.ModuleList) else m(h)
        return list(self.out(h).split(list(CLASSES), 1))


class DiTBlock(nn.Module):
    def __init__(self, d, heads, emb, mlp=4.0):
        super().__init__()
        self.heads = heads
        self.n1 = nn.LayerNorm(d, elementwise_affine=False, eps=1e-6)
        self.qkv, self.proj = nn.Linear(d, 3 * d), nn.Linear(d, d)
        self.n2 = nn.LayerNorm(d, elementwise_affine=False, eps=1e-6)
        self.fc1, self.fc2 = nn.Linear(d, int(d * mlp)), nn.Linear(int(d * mlp), d)
        self.ada = nn.Linear(emb, 6 * d)
        nn.init.zeros_(self.ada.weight)
        nn.init.zeros_(self.ada.bias)

    def forward(self, x, e, kpm=None):
        s1, b1, g1, s2, b2, g2 = self.ada(F.silu(e))[:, None].chunk(6, -1)
        B, N, D = x.shape
        h = self.n1(x) * (1 + s1) + b1
        q, k, v = self.qkv(h).reshape(B, N, 3, self.heads, D // self.heads).permute(2, 0, 3, 1, 4)
        h = F.scaled_dot_product_attention(q, k, v, attn_mask=kpm)
        x = x + g1 * self.proj(h.transpose(1, 2).reshape(B, N, D))
        h = self.n2(x) * (1 + s2) + b2
        return x + g2 * self.fc2(F.gelu(self.fc1(h), approximate="tanh"))


class DiT(nn.Module):
    def __init__(self, d=384, depth=12, heads=6, patch=4, c0=128, emb=256):
        super().__init__()
        self.config = dict(kind="dit", d=d, depth=depth, heads=heads, patch=patch, c0=c0, emb=emb)
        self.p = patch
        self.cond = CondEmbed(emb, c0)
        self.patchify = nn.Conv2d(c0, d, patch, stride=patch)
        self.posf = nn.Sequential(nn.Linear(64, d), nn.SiLU(), nn.Linear(d, d))
        self.blocks = nn.ModuleList(DiTBlock(d, heads, emb) for _ in range(depth))
        self.nf = nn.LayerNorm(d, elementwise_affine=False, eps=1e-6)
        self.ada_f = nn.Linear(emb, 2 * d)
        self.head = nn.Linear(d, patch * patch * sum(CLASSES))
        nn.init.zeros_(self.ada_f.weight)
        nn.init.zeros_(self.ada_f.bias)
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def pos_features(self, coords):
        c = F.avg_pool2d(coords, self.p).flatten(2).transpose(1, 2)    # [B,N,2] map coords of patch centres
        f = torch.exp(torch.linspace(0, math.log(256), 16, device=c.device))
        a = c[..., None] * f * math.pi                                 # [B,N,2,16]
        return torch.cat([a.sin(), a.cos()], -1).flatten(2)            # [B,N,64]

    def forward(self, tokens, coords, valid, sketch, cond, t):
        h, e = self.cond(tokens, coords, valid, sketch, cond, t)
        B, _, H, W = h.shape
        x = self.patchify(h).flatten(2).transpose(1, 2) + self.posf(self.pos_features(coords))
        on = F.max_pool2d(valid[:, None].float(), self.p).flatten(1) > 0         # patch has map tiles
        kpm = None
        if not bool(on.all()):
            kpm = on[:, None, None, :]   # attend only to on-map patches
        for blk in self.blocks:
            x = blk(x, e, kpm)
        s, b = self.ada_f(F.silu(e))[:, None].chunk(2, -1)
        x = self.head(self.nf(x) * (1 + s) + b)                                 # [B,N,p*p*K]
        K, p = sum(CLASSES), self.p
        x = x.reshape(B, H // p, W // p, p, p, K).permute(0, 5, 1, 3, 2, 4).reshape(B, K, H, W)
        return list(x.split(list(CLASSES), 1))


def build(kind="unet", **kw):
    return UNet(**kw) if kind == "unet" else DiT(**kw)


def from_config(cfg):
    cfg = dict(cfg)
    kind = cfg.pop("kind")
    if kind == "unet":
        cfg["ch"], cfg["attn"] = tuple(cfg["ch"]), tuple(cfg["attn"])
    return build(kind, **cfg)


# ---- LoRA ----------------------------------------------------------------------------------

class LoRALinear(nn.Module):
    def __init__(self, base, r, alpha):
        super().__init__()
        self.base, self.scale = base, alpha / r
        self.a = nn.Linear(base.in_features, r, bias=False)
        self.b = nn.Linear(r, base.out_features, bias=False)
        nn.init.kaiming_uniform_(self.a.weight, a=math.sqrt(5))
        nn.init.zeros_(self.b.weight)

    def forward(self, x):
        return self.base(x) + self.b(self.a(x)) * self.scale


class LoRAConv(nn.Module):
    def __init__(self, base, r, alpha):
        super().__init__()
        self.base, self.scale = base, alpha / r
        self.a = nn.Conv2d(base.in_channels, r, base.kernel_size, base.stride, base.padding, bias=False)
        self.b = nn.Conv2d(r, base.out_channels, 1, bias=False)
        nn.init.kaiming_uniform_(self.a.weight, a=math.sqrt(5))
        nn.init.zeros_(self.b.weight)

    def forward(self, x):
        return self.base(x) + self.b(self.a(x)) * self.scale


def add_lora(model, r=16, alpha=16):
    """Freeze the model; wrap Linear/Conv2d layers of the backbone blocks with LoRA; keep the
    condition embeddings and output head trainable (small, and the classic label lives there)."""
    for p in model.parameters():
        p.requires_grad_(False)

    def wrap(mod):
        for name, ch in mod.named_children():
            if isinstance(ch, nn.Linear) and min(ch.in_features, ch.out_features) > r:
                setattr(mod, name, LoRALinear(ch, r, alpha))
            elif isinstance(ch, nn.Conv2d) and min(ch.in_channels, ch.out_channels) > r:
                setattr(mod, name, LoRAConv(ch, r, alpha))
            else:
                wrap(ch)
    for part in ("down", "up", "mid", "blocks", "patchify"):
        if hasattr(model, part):
            m = getattr(model, part)
            if isinstance(m, nn.Conv2d):
                setattr(model, part, LoRAConv(m, r, alpha))
            else:
                wrap(m)
    for p in model.cond.parameters():
        p.requires_grad_(True)
    head = next(getattr(model, k) for k in ("out", "head", "heads") if hasattr(model, k))   # heads: object GridNet
    for p in head.parameters():
        p.requires_grad_(True)
    return model


def merge_lora(model):
    """Fold LoRA updates into the base weights (for EMA bookkeeping and export)."""
    for name, ch in list(model.named_children()):
        if isinstance(ch, LoRALinear):
            ch.base.weight.data += (ch.b.weight @ ch.a.weight) * ch.scale
            setattr(model, name, ch.base)
        elif isinstance(ch, LoRAConv):
            w = torch.einsum("or,rikl->oikl", ch.b.weight[:, :, 0, 0], ch.a.weight)
            ch.base.weight.data += w * ch.scale
            setattr(model, name, ch.base)
        else:
            merge_lora(ch)
    for p in model.parameters():
        p.requires_grad_(True)
    return model


# ---- training / sampling --------------------------------------------------------------------

def to_device(batch, device):
    out = {k: torch.as_tensor(batch[k]).to(device, non_blocking=True) for k in ("tiles", "valid", "coords", "sketch")}
    out["cond"] = {k: torch.as_tensor(v).to(device) for k, v in batch["cond"].items()}
    return out


def drop_conditions(b, p_drop=P_DROP, drop=None):
    """Replace each droppable condition by its null value, per item with probability p_drop
    (or per the given dict of bool [B] masks). Returns (cond, sketch)."""
    cond, sketch = dict(b["cond"]), b["sketch"]
    B = sketch.shape[0]
    dev = sketch.device

    joint = torch.rand(B, device=dev) < P_DROP_ALL   # all conditions at once (unconditional / CFG)

    def mask(k):
        if drop is not None:
            return drop.get(k, torch.zeros(B, dtype=torch.bool, device=dev))
        return (torch.rand(B, device=dev) < p_drop) | joint
    m = mask("source")
    cond["source"] = torch.where(m, torch.full_like(cond["source"], NULL["source"]), cond["source"])
    m = mask("players")
    cond["players"] = torch.where(m, torch.full_like(cond["players"], NULL["players"]), cond["players"])
    m = mask("features")
    cond["features"] = cond["features"] * (~m)[:, None]
    cond["features_on"] = (~m).long()
    m = mask("crop")
    cond["crop"] = cond["crop"] * (~m)
    cond["crop_on"] = (~m).long()
    m = mask("sketch")
    sketch = torch.where(m[:, None, None] & (sketch != SKETCH_PAD), torch.full_like(sketch, NULL["sketch"]), sketch)
    return cond, sketch


def mask_items(tiles, valid, t, generator=None):
    B = tiles.shape[0]
    r = torch.rand(tiles.shape, device=tiles.device, generator=generator)
    hide = (r < t.view(B, 1, 1, 1)) & valid[:, None]
    tokens = tiles.clone()
    for c in range(N_CH):
        tokens[:, c][hide[:, c]] = MASK[c]
    return tokens, hide


def loss_fn(model, b, p_drop=P_DROP, t=None, drop=None):
    """Masked cross-entropy, averaged over hidden items, per channel. Returns (total, [per channel])."""
    tiles, valid = b["tiles"], b["valid"]
    B = tiles.shape[0]
    if t is None:  # stratified t in (0.02, 1]
        t = ((torch.arange(B, device=tiles.device) + torch.rand(B, device=tiles.device)) / B).clamp(0.02, 1)
    tokens, hide = mask_items(tiles, valid, t)
    cond, sketch = drop_conditions(b, p_drop, drop)
    logits = model(tokens, b["coords"], valid, sketch, cond, t)
    per = []
    for c in range(N_CH):
        m = hide[:, c]
        if m.any():
            per.append(F.cross_entropy(logits[c].float().permute(0, 2, 3, 1)[m], tiles[:, c][m]))
        else:
            per.append(logits[c].sum() * 0)
    return sum(per), per


def all_dropped(B, device):
    return {k: torch.ones(B, dtype=torch.bool, device=device) for k in DROPPABLE}


@torch.no_grad()
def sample(model, S, *, source=1, underground=0, players=None, features=None, sketch=None, steps=64,
           guidance=1.0, temperature=1.0, known=None, batch=1, device="cuda", seed=None, side_mult=8):
    """Generate `batch` map levels of side S.
    source: 0 vcmi / 1 classic / 2 hota / None (dropped). players: 0-8 or None. features: [F] or None.
    sketch: [S/8, S/8] terrain ids or None. known: [3,S,S] long (-1 = free) items to keep fixed.
    guidance: classifier-free guidance weight against the fully unconditional model.
    Returns long [batch, 3, S, S]."""
    g = torch.Generator(device=device)
    g.manual_seed(seed if seed is not None else int(torch.seed() % 2**62))
    H = -(-S // side_mult) * side_mult
    tokens = torch.empty(batch, N_CH, H, H, dtype=torch.long, device=device)
    valid = torch.zeros(batch, H, H, dtype=torch.bool, device=device)
    valid[:, :S, :S] = True
    for c in range(N_CH):
        tokens[:, c] = PAD[c]
        tokens[:, c, :S, :S] = MASK[c]
    if known is not None:
        k = torch.as_tensor(known, device=device)
        sel = k >= 0
        for c in range(N_CH):
            tokens[:, c, :S, :S][:, sel[c]] = k[c][sel[c]]
    yy, xx = torch.meshgrid(torch.arange(H, device=device), torch.arange(H, device=device), indexing="ij")
    coords = torch.stack([(xx + 0.5) / S, (yy + 0.5) / S]).float()[None].expand(batch, -1, -1, -1).contiguous()
    sk = torch.full((batch, H, H), SKETCH_PAD, dtype=torch.long, device=device)
    if sketch is not None:
        s = torch.as_tensor(sketch, device=device).long()
        s = s.repeat_interleave(8, 0).repeat_interleave(8, 1)[:S, :S]
        sk[:, :S, :S] = s
    else:
        sk[:, :S, :S] = 0
    from .data import N_FEAT as NF
    b = {"sketch": sk, "cond": {
        "source": torch.full((batch,), 0 if source is None else source, device=device),
        "underground": torch.full((batch,), underground, device=device),
        "size": torch.full((batch,), S / 144.0, device=device),
        "players": torch.full((batch,), 0 if players is None else players, device=device),
        "crop": torch.ones(batch, device=device),
        "features": (torch.as_tensor(features, device=device).float()[None].expand(batch, -1) if features is not None
                     else torch.zeros(batch, NF, device=device))}}
    drop = {k: torch.zeros(batch, dtype=torch.bool, device=device) for k in DROPPABLE}
    for k, v in (("source", source), ("players", players), ("features", features), ("sketch", sketch)):
        if v is None:
            drop[k] = torch.ones(batch, dtype=torch.bool, device=device)
    cond, skc = drop_conditions(b, drop=drop)
    ucond, usk = drop_conditions(b, drop=all_dropped(batch, device))
    for i in range(steps):
        t_now, t_next = 1 - i / steps, 1 - (i + 1) / steps
        hidden = torch.stack([tokens[:, c] == MASK[c] for c in range(N_CH)], 1)
        if not hidden.any():
            break
        frac = hidden.float().sum((1, 2, 3)) / (valid.sum((1, 2)) * N_CH)
        logits = model(tokens, coords, valid, skc, cond, frac)
        if guidance != 1.0:
            ul = model(tokens, coords, valid, usk, ucond, frac)
            logits = [u + guidance * (l - u) for l, u in zip(logits, ul)]
        reveal = (torch.rand(hidden.shape, device=device, generator=g) < (t_now - t_next) / t_now) & hidden
        if i == steps - 1:
            reveal = hidden
        for c in range(N_CH):
            tc = temperature[c] if isinstance(temperature, (list, tuple)) else temperature
            p = F.softmax(logits[c].float() / tc, 1).permute(0, 2, 3, 1)
            draw = torch.multinomial(p.reshape(-1, CLASSES[c]), 1, generator=g).view(batch, H, H)
            tokens[:, c] = torch.where(reveal[:, c], draw, tokens[:, c])
    return tokens[:, :, :S, :S]
