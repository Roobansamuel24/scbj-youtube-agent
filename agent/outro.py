"""Animated logo outro rendered as transparent PNG frames (overlaid by FFmpeg).
Logo pops in with a bounce, gold glow + slow light rays behind it, a shine sweeps across,
and soft sparkles rise. Rendered once per run and reused."""
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from . import config

W, H, FPS = 1080, 1920, 30
CX, CY = 540, 760          # logo centre
SIZE = 660                 # final logo diameter (px)


def _ease_out_back(x, s=1.9):
    x = min(max(x, 0.0), 1.0) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def render(out_dir: Path, seconds=None):
    seconds = seconds or config.OUTRO_SECONDS
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = out_dir / "%04d.png"
    n = int(seconds * FPS)
    if (out_dir / f"{n - 1:04d}.png").exists():
        return pattern
    logo = Image.open(config.ASSETS / "logo.png").convert("RGBA").resize((SIZE, SIZE), Image.LANCZOS)
    la = np.asarray(logo.split()[-1], np.float32) / 255

    # static layers
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.hypot(xx - CX, yy - CY)
    glow = np.exp(-(r / 430) ** 2)                       # soft gold halo
    ang = np.arctan2(yy - CY, xx - CX)
    ring = Image.new("L", (SIZE + 60, SIZE + 60), 0)
    ImageDraw.Draw(ring).ellipse([8, 8, SIZE + 52, SIZE + 52], outline=255, width=7)
    ring = np.asarray(ring.filter(ImageFilter.GaussianBlur(6)), np.float32) / 255
    rng = np.random.default_rng(3)
    sparks = [(rng.uniform(120, 960), rng.uniform(900, 1500), rng.uniform(2, 5), rng.uniform(40, 110),
               rng.uniform(0, 1.2)) for _ in range(34)]
    gold = np.array([242, 192, 99], np.float32)

    for i in range(n):
        t = i / FPS
        rgb = np.zeros((H, W, 3), np.float32)
        a = np.zeros((H, W), np.float32)
        # glow + rays (fade in, gentle pulse)
        g = _ease(t / 0.6) * (0.55 + 0.08 * math.sin(t * 4))
        rays = (0.5 + 0.5 * np.sin(ang * 14 + t * 0.6)) ** 6 * np.exp(-r / 520) * _ease((t - 0.2) / 0.8) * 0.5
        lay = np.clip(glow * g + rays, 0, 1)
        rgb += lay[..., None] * gold
        a = np.maximum(a, lay * 0.85)
        # sparkles rising
        sp = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(sp)
        for x, y0, rad, speed, delay in sparks:
            tt = t - delay
            if tt <= 0:
                continue
            y = y0 - speed * tt
            alpha = max(0.0, min(1.0, tt / 0.4)) * max(0.0, 1 - tt / 3.0)
            d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=int(255 * alpha))
        spa = np.asarray(sp.filter(ImageFilter.GaussianBlur(1.5)), np.float32) / 255
        rgb = rgb * (1 - spa[..., None]) + spa[..., None] * np.array([255, 236, 180], np.float32)
        a = np.maximum(a, spa)
        # logo: pop + small rotation
        s = _ease_out_back(t / 0.75) if t < 0.75 else 1.0
        s = max(s, 0.01)
        rot = -10 * (1 - _ease(t / 0.75))
        op = _ease(t / 0.35)
        if s > 0.02:
            sz = max(2, int(SIZE * s))
            lg = logo.resize((sz, sz), Image.LANCZOS).rotate(rot, resample=Image.BICUBIC)
            lrgb = np.asarray(lg, np.float32)
            lal = lrgb[..., 3] / 255 * op
            # shine sweep across the logo (t = 1.0..1.7 s)
            st = (t - 1.0) / 0.7
            if 0 <= st <= 1:
                ly, lx = np.mgrid[0:sz, 0:sz].astype(np.float32)
                band = np.exp(-(((lx + ly) / (2 * sz) - (st * 1.6 - 0.3)) / 0.06) ** 2) * 0.55
                lrgb[..., :3] = np.clip(lrgb[..., :3] + band[..., None] * 255 * (lal[..., None] > 0), 0, 255)
            x0, y0 = CX - sz // 2, CY - sz // 2
            xs, ys = max(0, -x0), max(0, -y0)
            xe, ye = min(sz, W - x0), min(sz, H - y0)
            sl = (slice(y0 + ys, y0 + ye), slice(x0 + xs, x0 + xe))
            la_ = lal[ys:ye, xs:xe]
            rgb[sl] = rgb[sl] * (1 - la_[..., None]) + lrgb[ys:ye, xs:xe, :3] * la_[..., None]
            a[sl] = np.maximum(a[sl], la_)
            # thin gold ring after landing
            if t > 0.6:
                rr = ring if s == 1.0 else None
                if rr is not None:
                    k = _ease((t - 0.6) / 0.4) * 0.9
                    rs = rr.shape[0]
                    rx0, ry0 = CX - rs // 2, CY - rs // 2
                    sl2 = (slice(ry0, ry0 + rs), slice(rx0, rx0 + rs))
                    ra = rr * k
                    rgb[sl2] = rgb[sl2] * (1 - ra[..., None]) + gold * ra[..., None]
                    a[sl2] = np.maximum(a[sl2], ra)
        frame = np.dstack([np.clip(rgb, 0, 255), np.clip(a * 255, 0, 255)]).astype(np.uint8)
        Image.fromarray(frame, "RGBA").save(out_dir / f"{i:04d}.png", compress_level=1)
    return pattern
