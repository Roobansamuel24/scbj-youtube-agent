"""Free automatic fallback: make each shot from a generated 3D still + cinematic camera motion.
Images: Gemini image model (free tier, if this key has one) -> Pollinations.ai (free, no key)."""
import base64
import math
import random
import re
import subprocess
import time
import urllib.parse
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFilter
from . import config, gemini

W, H, FPS = 1080, 1920, 30
STILL_STYLE = ("cinematic still frame from a Pixar-style 3D animated feature film, cinematic lighting, "
               "soft volumetric light, shallow depth of field, highly detailed skin, hair and fabric, "
               "expressive face, warm color grade, vertical 9:16 composition, subject centered, "
               "no text, no letters, no watermark")
MOVES = ["hook", "rise", "pan_right", "pull_out", "pan_left", "push_in"]
MAX_TRIES = 3


FACELESS = ("empty uninhabited scene, no people, no humans, no figures, no hands, ")


def image_prompt(veo_prompt, faceless=False):
    t = veo_prompt.split("Pixar-style 3D animation")[0]
    sents = re.split(r"(?<=[.!?])\s+", t)
    keep = [s for s in sents if not re.match(r"\s*(Camera|Ambient|Sound|Music)\b", s, re.I)]
    body = " ".join(keep).strip()
    if faceless:
        body = "An empty scene with nobody in it: " + body
    return body + " " + (FACELESS if faceless else "") + STILL_STYLE


# ------------------------------------------------------------------ image sources
def _gemini_image_models():
    try:
        r = requests.get(f"{gemini.BASE}/models", headers={"x-goog-api-key": config.GEMINI_API_KEY},
                         params={"pageSize": 200}, timeout=30)
        r.raise_for_status()
        return [m["name"].split("/", 1)[-1] for m in r.json().get("models", [])
                if "image" in m["name"] and "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception as e:
        print("image model list failed:", e)
        return []


def gemini_image(prompt, refs, models):
    parts = [{"inline_data": {"mime_type": "image/png", "data": base64.b64encode(r).decode()}} for r in refs]
    if refs:
        prompt = ("Keep the SAME characters (face, hair, clothes) and art style as the reference image. "
                  + prompt)
    parts.append({"text": prompt})
    for m in models:
        try:
            r = requests.post(f"{gemini.BASE}/models/{m}:generateContent", timeout=(15, 180),
                              headers={"x-goog-api-key": config.GEMINI_API_KEY},
                              json={"contents": [{"role": "user", "parts": parts}],
                                    "generationConfig": {"responseModalities": ["TEXT", "IMAGE"],
                                                         "imageConfig": {"aspectRatio": "9:16"}}})
        except requests.RequestException as e:
            print(f"gemini image {m}: {type(e).__name__}")
            continue
        print(f"gemini image {m}: HTTP {r.status_code}")
        if r.status_code != 200:
            continue
        for c in r.json().get("candidates", []):
            for p in c.get("content", {}).get("parts", []):
                d = p.get("inlineData") or p.get("inline_data")
                if d and d.get("data"):
                    return base64.b64decode(d["data"]), m
    return None, None


def pollinations(prompt, seed):
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:1500]) +
           f"?width=864&height=1536&seed={seed}&model=flux&nologo=true&enhance=false")
    for attempt in range(10):                       # free service: be patient (~12 min max)
        try:
            r = requests.get(url, timeout=(15, 180))
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                return r.content
            print(f"pollinations HTTP {r.status_code}: {r.text[:120]}")
        except requests.RequestException as e:
            print(f"pollinations: {type(e).__name__}")
        time.sleep(min(50 + 10 * attempt, 100))
    return None


class ImageServiceBusy(RuntimeError):
    pass


def make_images(ep, work: Path):
    work.mkdir(parents=True, exist_ok=True)
    models = _gemini_image_models() if config.GEMINI_API_KEY else []
    print("image models:", models or "none")
    seed = random.randint(1, 10 ** 6)
    refs, paths, used = [], [], []
    auto = ep.get("production") == "auto"
    for i, s in enumerate(ep["script"]["shots"]):
        prompt = image_prompt(s["veo_prompt"], faceless=auto)
        p = work / f"still_{i}.png"
        ok = work / f"still_{i}.ok"
        if p.exists() and ok.exists():                # made and checked on an earlier try
            paths.append(p)
            used.append(ok.read_text() or "earlier")
            continue
        for attempt in range(MAX_TRIES if auto else 1):
            data, src = (gemini_image(prompt, refs[:1], models) if models else (None, None))
            if models and not data:
                models = []          # no free image quota on this key today: stop asking Gemini
            if not data:
                data, src = pollinations(prompt, seed + 1000 * i + attempt), "pollinations-flux"
            if not data:
                raise ImageServiceBusy(f"the free image service is busy (shot {i + 1})")
            p.write_bytes(data)
            Image.open(p).convert("RGB").save(p)
            if not auto or not has_people(p):
                break
            print(f"shot {i + 1}: people found, redrawing ({attempt + 1}/{MAX_TRIES})")
            time.sleep(46)
        else:
            raise PeopleInImages(f"shot {i + 1} kept showing people after {MAX_TRIES} tries")
        ok.write_text(src)
        if not refs and src != "pollinations-flux":
            refs.append(p.read_bytes())
        paths.append(p)
        used.append(src)
        if i < len(ep["script"]["shots"]) - 1 and src == "pollinations-flux":
            time.sleep(46)       # free tier: 1 image per 45 s
    return paths, used


# ------------------------------------------------------------------ people check
class PeopleInImages(RuntimeError):
    pass


def has_people(path):
    """True if the image shows any person, face, hand or body. Gemini looks first; OpenCV is the backup."""
    from io import BytesIO
    im = Image.open(path).convert("RGB")
    im.thumbnail((768, 768))
    buf = BytesIO()
    im.save(buf, "JPEG", quality=85)
    if config.GEMINI_API_KEY:
        try:
            r = gemini.generate_json(
                "Look carefully at this image. Does it show ANY human or human-like character: a face, "
                "a head, a person (even small, far away, from behind or as a silhouette), hands, arms, "
                "feet or a body? Statues, paintings and reflections of people count too. Return JSON "
                '{"people": true or false, "what": "short reason"}', temperature=0.0, images=[buf.getvalue()])
            print(f"  people check {Path(path).name}: {r}")
            return bool(r.get("people"))
        except Exception as e:
            print("  Gemini people check failed, using OpenCV:", e)
    try:
        import cv2
        g = cv2.equalizeHist(cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2GRAY))
        ms = int(min(g.shape) * 0.06)
        for f in ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml"):
            if len(cv2.CascadeClassifier(cv2.data.haarcascades + f).detectMultiScale(g, 1.1, 6, minSize=(ms, ms))):
                return True
    except Exception as e:
        print("  OpenCV check failed:", e)
    return False


# ------------------------------------------------------------------ motion
def _leak(path):
    """Soft warm light leak that drifts across the frame (screen-blended)."""
    if path.exists():
        return path
    im = Image.new("RGB", (W * 2, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for cx, cy, r, col in [(700, 500, 520, (255, 170, 70)), (1500, 1300, 650, (255, 210, 130))]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
    im.filter(ImageFilter.GaussianBlur(260)).save(path)
    return path


def _particles(path, seconds=6, fps=FPS):
    """Loopable golden dust / bokeh drifting upward on black (screen-blended, so black = no change)."""
    if path.exists():
        return path
    import numpy as np
    w, h, n = W // 2, H // 2, int(seconds * fps)
    rng = np.random.default_rng(7)
    pts = [(rng.uniform(0, w), rng.uniform(0, h), rng.uniform(1.2, 4.5), rng.uniform(0.25, 0.9),
            rng.uniform(0, 6.28), rng.uniform(0.3, 1.0)) for _ in range(46)]
    frames = path.parent / "_pfr"
    frames.mkdir(exist_ok=True)
    for f in range(n):
        t = f / n
        im = Image.new("RGB", (w, h), (0, 0, 0))
        d = ImageDraw.Draw(im)
        for x, y, r, sp, ph, br in pts:
            yy = (y - t * h * sp) % h                     # whole drift loops exactly
            xx = x + 10 * math.sin(2 * math.pi * t * 2 + ph)
            a = br * (0.6 + 0.4 * math.sin(2 * math.pi * t * 3 + ph))
            col = (int(255 * a), int(200 * a), int(120 * a))
            d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=col)
        im.filter(ImageFilter.GaussianBlur(1.6)).save(frames / f"{f:04d}.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames / "%04d.png"),
                    "-vf", f"scale={W}:{H}", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(path)],
                   check=True)
    return path


def make_clip(img, out, move, dur=8.0, work=None):
    """Smooth Ken Burns move on a high-res still, a gentle breathing light and a drifting light leak."""
    z = 0.14
    big = f"scale={int(W * 1.25)}:{int(H * 1.25)}:force_original_aspect_ratio=increase:flags=lanczos,crop={int(W * 1.25)}:{int(H * 1.25)}"
    p = f"(t/{dur})"
    e = f"(0.5-0.5*cos(PI*{p}))"                      # ease in-out
    if move == "hook":                                  # faster, deeper push for the first 3 seconds
        sc, x, y = f"1+0.22*(1-pow(1-{p},2.2))", "(iw-ow)/2", "(ih-oh)/2"
    elif move == "push_in":
        sc, x, y = f"1+{z}*{e}", "(iw-ow)/2", "(ih-oh)/2"
    elif move == "pull_out":
        sc, x, y = f"1+{z}-{z}*{e}", "(iw-ow)/2", "(ih-oh)/2"
    elif move == "pan_right":
        sc, x, y = "1.06", f"(iw-ow)*{e}", "(ih-oh)/2"
    elif move == "pan_left":
        sc, x, y = "1.06", f"(iw-ow)*(1-{e})", "(ih-oh)/2"
    else:  # rise
        sc, x, y = "1.06", "(iw-ow)/2", f"(ih-oh)*(1-{e})"
    leak = _leak((work or Path(out).parent) / "_leak.png")
    dust = _particles((work or Path(out).parent) / "_dust.mp4")
    fc = (f"[0:v]{big},scale=w='trunc({W}*({sc})/2)*2':h='trunc({H}*({sc})/2)*2':eval=frame:flags=bicubic,"
          f"crop={W}:{H}:x='{x}':y='{y}',eq=brightness='0.015*sin(2*PI*t/5)':eval=frame,setsar=1[b];"
          f"[1:v]scale={W * 2}:{H},crop={W}:{H}:x='({W})*t/{dur}':y=0,format=gbrp[l];"
          f"[2:v]format=gbrp,trim=duration={dur},setpts=PTS-STARTPTS[d];"
          f"[b]format=gbrp[bb];[bb][l]blend=all_mode=screen:all_opacity=0.18[bl];"
          f"[bl][d]blend=all_mode=screen:all_opacity=0.55,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur}",
                    "-i", str(img), "-loop", "1", "-framerate", str(FPS), "-t", f"{dur}", "-i", str(leak),
                    "-stream_loop", "-1", "-i", str(dust),
                    "-filter_complex", fc, "-map", "[v]", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "16", "-t", f"{dur}", str(out)], check=True)
    return Path(out)


def make_clips(ep, work: Path):
    imgs, used = make_images(ep, work)
    clips = [make_clip(p, work / f"clip_{i}.mp4", MOVES[i % len(MOVES)], work=work) for i, p in enumerate(imgs)]
    return clips, used
