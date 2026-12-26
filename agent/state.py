"""Tiny JSON state store kept inside the repo (committed back by the workflow)."""
import json
from datetime import datetime, timezone
from . import config

config.EPISODES_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = config.STATE_DIR / "state.json"


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"telegram_offset": 0, "current": None, "feedback": []}


def save(s):
    STATE_FILE.write_text(json.dumps(s, indent=2, ensure_ascii=False))


def ep_path(eid):
    return config.EPISODES_DIR / f"{eid}.json"


def load_ep(eid):
    p = ep_path(eid)
    return json.loads(p.read_text()) if eid and p.exists() else None


def save_ep(ep):
    ep["updated"] = now_iso()
    ep_path(ep["id"]).write_text(json.dumps(ep, indent=2, ensure_ascii=False))


def recent_episodes(n=20):
    eps = [json.loads(p.read_text()) for p in sorted(config.EPISODES_DIR.glob("*.json"))]
    return eps[-n:]
