"""Gemini API (free tier, no billing needed) for text/JSON generation only.
Model names change often, so we ask the API which models this key can use."""
import json
import re
import time
import requests
from . import config

BASE = "https://generativelanguage.googleapis.com/v1beta"
SKIP = ("image", "tts", "audio", "live", "embedding", "vision", "learnlm", "robotics", "computer", "native")
_cache = None


def _version(name):
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
    return float(m.group(1)) if m else 0.0


def _models():
    """Preferred order: configured model, then newest Flash, Flash-Lite, then Pro (all free-tier)."""
    global _cache
    if _cache is not None:
        return _cache
    names = []
    try:
        r = requests.get(f"{BASE}/models", headers={"x-goog-api-key": config.GEMINI_API_KEY},
                         params={"pageSize": 200}, timeout=30)
        r.raise_for_status()
        for m in r.json().get("models", []):
            n = m["name"].split("/", 1)[-1]
            if "generateContent" in m.get("supportedGenerationMethods", []) and n.startswith("gemini") \
                    and not any(s in n for s in SKIP):
                names.append(n)
    except Exception as e:
        print("could not list models:", e)
    print("models available to this key:", ", ".join(names) or "(none listed)")

    def rank(n):
        tier = 0 if ("flash" in n and "lite" not in n) else 1 if "lite" in n else 2
        preview = 1 if ("preview" in n or "exp" in n) else 0
        return (tier, preview, -_version(n), "latest" in n)
    ordered = sorted(names, key=rank)
    pref = [m for m in [config.GEMINI_MODEL] if m and (m in names or not names)]
    _cache = list(dict.fromkeys(pref + ordered + ["gemini-flash-latest", "gemini-flash-lite-latest"]))[:6]
    print("will try:", ", ".join(_cache))
    return _cache


def _parts(prompt, images):
    import base64
    parts = [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}}
             for b in (images or [])]
    return parts + [{"text": prompt}]


PER_REQUEST = 150   # seconds one model may take to answer
CALL_BUDGET = 420   # seconds for one question across all models


def generate_json(prompt, temperature=0.9, images=None):
    """Ask Gemini for a JSON object; tries several free models with retries."""
    last = None
    deadline = time.time() + CALL_BUDGET
    for model in _models():
        if time.time() > deadline:
            break
        for attempt in range(2):
            left = deadline - time.time()
            if left < 20:
                break
            gen = {"temperature": temperature, "responseMimeType": "application/json"}
            try:
                r = requests.post(f"{BASE}/models/{model}:generateContent",
                                  headers={"x-goog-api-key": config.GEMINI_API_KEY},
                                  json={"contents": [{"role": "user", "parts": _parts(prompt, images)}],
                                        "generationConfig": gen},
                                  timeout=(15, min(PER_REQUEST, left)))
            except requests.exceptions.Timeout:
                last = f"{model}: too slow (>{int(min(PER_REQUEST, left))}s)"
                print("gemini:", last, "-> next model")
                break                      # a slow model stays slow: move on
            except requests.exceptions.RequestException as e:
                last = f"{model}: {type(e).__name__}"
                print("gemini retry:", last)
                continue
            print(f"gemini {model}: HTTP {r.status_code}")
            if r.status_code in (400, 404):
                last = f"{model}: HTTP {r.status_code} {r.text[:200]}"
                break
            if r.status_code in (429, 500, 503):
                last = f"{model}: HTTP {r.status_code} {r.text[:200]}"
                time.sleep(15 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise RuntimeError(f"Gemini error {r.status_code}: {r.text[:500]}")
            data = r.json()
            try:
                parts = data["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            except (KeyError, IndexError):
                last = f"{model}: empty response {json.dumps(data)[:300]}"
                continue
            if text.startswith("```"):
                text = text.strip("`").split("\n", 1)[1]
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                last = f"{model}: response was not valid JSON"
                continue
    raise RuntimeError(f"Gemini unavailable: {last}")
