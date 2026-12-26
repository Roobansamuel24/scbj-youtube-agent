"""Gemini API (free tier, no billing needed) for text/JSON generation only."""
import json
import time
import requests
from . import config

BASE = "https://generativelanguage.googleapis.com/v1beta"
FALLBACK_MODELS = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest"]


def _models():
    seen, out = set(), []
    for m in [config.GEMINI_MODEL] + FALLBACK_MODELS:
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


def generate_json(prompt, temperature=0.9):
    """Ask Gemini for a JSON object. Tries the configured model, then free fallbacks."""
    last = None
    for model in _models():
        for attempt in range(3):
            r = requests.post(
                f"{BASE}/models/{model}:generateContent",
                headers={"x-goog-api-key": config.GEMINI_API_KEY},
                json={"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                      "generationConfig": {"temperature": temperature,
                                           "responseMimeType": "application/json"}},
                timeout=180)
            if r.status_code == 404:
                last = f"model {model} not found"
                break
            if r.status_code in (429, 500, 503):
                last = f"{model}: HTTP {r.status_code} {r.text[:200]}"
                time.sleep(20 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise RuntimeError(f"Gemini error {r.status_code}: {r.text[:500]}")
            data = r.json()
            try:
                text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError):
                last = f"{model}: empty response {json.dumps(data)[:300]}"
                continue
            text = text.strip()
            if text.startswith("```"):
                text = text.strip("`").split("\n", 1)[1]
            return json.loads(text)
    raise RuntimeError(f"Gemini unavailable: {last}")
