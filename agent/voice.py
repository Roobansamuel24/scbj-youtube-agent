"""Free, local narration with Kokoro (open-source TTS, runs on CPU)."""
from pathlib import Path
import urllib.request
import numpy as np
import soundfile as sf
from . import config

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = ["kokoro-v1.0.onnx", "voices-v1.0.bin"]
SR = 24000
_k = None


def _kokoro():
    global _k
    if _k is None:
        from kokoro_onnx import Kokoro
        config.KOKORO_DIR.mkdir(parents=True, exist_ok=True)
        for f in FILES:
            p = config.KOKORO_DIR / f
            if not p.exists():
                print("downloading", f)
                urllib.request.urlretrieve(MODEL_URL + f, p)
        _k = Kokoro(str(config.KOKORO_DIR / FILES[0]), str(config.KOKORO_DIR / FILES[1]))
    return _k


def _trim(a):
    idx = np.where(np.abs(a) > 0.01)[0]
    return a[max(idx[0] - 240, 0): idx[-1] + 480] if len(idx) else a


def narrate(text, out: Path):
    """Write narration WAV; returns duration in seconds."""
    a, sr = _kokoro().create(text, voice=config.KOKORO_VOICE, speed=config.KOKORO_SPEED, lang="en-us")
    a = _trim(a)
    sf.write(out, a, sr)
    return len(a) / sr
