"""All settings come from environment variables (GitHub Actions secrets / variables)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "state"
EPISODES_DIR = STATE_DIR / "episodes"
ASSETS = ROOT / "assets"
WORK = Path(os.environ.get("AGENT_WORK", "/tmp/yt-agent-work"))


def env(name, default=None):
    v = os.environ.get(name, "")
    return v if v.strip() else default


# Secrets
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")
GEMINI_API_KEY = env("GEMINI_API_KEY")
YOUTUBE_API_KEY = env("YOUTUBE_API_KEY")
YT_CLIENT_ID = env("YT_CLIENT_ID")
YT_CLIENT_SECRET = env("YT_CLIENT_SECRET")
YT_REFRESH_TOKEN = env("YT_REFRESH_TOKEN")
IG_ACCESS_TOKEN = env("IG_ACCESS_TOKEN")
PLAN_TIME = env("PLAN_TIME", "11:00")            # daily script time, in TIMEZONE
TIMEZONE = env("TIMEZONE", "Asia/Kolkata")
LOOP_MINUTES = float(env("LOOP_MINUTES", "330"))  # how long one always-on run stays awake
IG_GRAPH_VERSION = env("IG_GRAPH_VERSION", "v24.0")

# Settings (GitHub "variables"; all optional)
GEMINI_MODEL = env("GEMINI_MODEL")  # optional override; otherwise auto-picked
SHOTS = int(env("SHOTS", "6"))
KOKORO_VOICE = env("KOKORO_VOICE", "af_heart")
KOKORO_SPEED = float(env("KOKORO_SPEED", "0.92"))
KOKORO_DIR = Path(env("KOKORO_DIR", str(Path.home() / ".cache" / "kokoro")))
YOUTUBE_PRIVACY = env("YOUTUBE_PRIVACY", "private")  # private | unlisted | public
YOUTUBE_CATEGORY = env("YOUTUBE_CATEGORY", "22")      # 22 = People & Blogs
# YouTube only requires the "altered or synthetic" label for REALISTIC content. Clearly animated
# (Pixar-style 3D) videos are exempt. Set to "true" for any photo-real people, places or events.
DECLARE_SYNTHETIC = env("DECLARE_SYNTHETIC", "false").lower() == "true"
BIBLE_TRANSLATION = env("BIBLE_TRANSLATION", "web")   # World English Bible: public domain
CHANNEL_NAME = env("CHANNEL_NAME", "Still Coming Back")
CHANNEL_HANDLE = env("CHANNEL_HANDLE", "@StillComingBackJesus")
OUTRO_SECONDS = float(env("OUTRO_SECONDS", "4.0"))
OUTRO_CTA = env("OUTRO_CTA", "FOLLOW FOR DAILY HOPE")
OUTRO_PLATFORMS = env("OUTRO_PLATFORMS", "on YouTube & Instagram")
TAGLINE = env("TAGLINE", "Falling. Returning. Growing. A real journey with God.")
CENTRAL_MESSAGE = env("CENTRAL_MESSAGE", "Your story isn't over. No matter how far you've fallen, you can still come back to Jesus.")
