"""Optional: generate clips with the Veo API using the Gemini key.
Only works if Google allows Veo for this key (without billing it is normally refused)."""
import time
import requests
from . import config

BASE = "https://generativelanguage.googleapis.com/v1beta"


def models():
    r = requests.get(f"{BASE}/models", headers={"x-goog-api-key": config.GEMINI_API_KEY},
                     params={"pageSize": 200}, timeout=30)
    r.raise_for_status()
    out = []
    for m in r.json().get("models", []):
        n = m["name"].split("/", 1)[-1]
        if "veo" in n or "predictLongRunning" in m.get("supportedGenerationMethods", []):
            out.append(n)
    return out


def generate(prompt, dest, model, aspect="9:16", timeout_s=900):
    """Returns (ok, message)."""
    h = {"x-goog-api-key": config.GEMINI_API_KEY}
    r = requests.post(f"{BASE}/models/{model}:predictLongRunning", headers=h, timeout=60,
                      json={"instances": [{"prompt": prompt}], "parameters": {"aspectRatio": aspect}})
    if r.status_code != 200:
        return False, f"HTTP {r.status_code}: {r.text[:400]}"
    op = r.json()["name"]
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        time.sleep(10)
        j = requests.get(f"{BASE}/{op}", headers=h, timeout=60).json()
        if j.get("done"):
            if "error" in j:
                return False, f"generation error: {j['error']}"
            try:
                uri = j["response"]["generateVideoResponse"]["generatedSamples"][0]["video"]["uri"]
            except (KeyError, IndexError):
                return False, f"no video in response: {str(j)[:400]}"
            v = requests.get(uri, headers=h, timeout=300, allow_redirects=True)
            v.raise_for_status()
            open(dest, "wb").write(v.content)
            return True, f"saved {len(v.content) // 1024} KB"
    return False, "timed out waiting for Veo"
