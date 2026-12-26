"""Ready-to-copy captions for YouTube Shorts and Instagram Reels."""
from . import config

CORE = ["#Jesus", "#ChristianShorts", "#Faith", "#BibleVerse"]
IG_CORE = ["#jesus", "#christianreels", "#faith", "#bibleverse", "#godslove"]


def _uniq(tags, limit):
    out, seen = [], set()
    for t in tags:
        t = "#" + t.lstrip("#").replace(" ", "")
        if t.lower() not in seen and len(t) > 1:
            seen.add(t.lower())
            out.append(t)
    return out[:limit]


def youtube(sc):
    q = sc.get("quote", {})
    title = sc["title"][:88]
    if "#shorts" not in title.lower():
        title += " #shorts"
    tags = _uniq(["#shorts"] + sc.get("hashtags", []) + CORE, 5)
    desc = (f"{sc.get('description', '').strip()}\n\n"
            f"📖 \"{q.get('text', '')}\" — {q.get('ref', '')} (WEB)\n\n"
            f"{config.TAGLINE}\nFollow for daily hope 🤍\n\n{' '.join(tags)}")
    return title, desc


def instagram(sc):
    q = sc.get("quote", {})
    hook = sc["shots"][0]["voiceover"] if sc.get("shots") else sc["title"]
    body = sc.get("description", "").strip().split("\n")[-1]
    cta = sc.get("pinned_comment", "Type 'Amen' if you believe it 🙏")
    niche = [h for h in sc.get("hashtags", []) if h.lower() not in ("#shorts",)]
    tags = _uniq([t.lower() for t in IG_CORE + niche], 5)
    return (f"{hook}\n\n{body}\n\n📖 \"{q.get('text', '')}\" — {q.get('ref', '')}\n\n"
            f"{cta}\n\nSend this to someone who needs a fresh start 🤍\n"
            f"Follow {config.CHANNEL_HANDLE} for daily hope.\n\n{' '.join(tags)}")
