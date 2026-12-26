"""Fetches exact verse text (World English Bible, public domain) and validates quotes."""
import re
import difflib
import requests
from . import config


def fetch(ref):
    """Return {'reference', 'text'} or None if the lookup fails."""
    try:
        r = requests.get(f"https://bible-api.com/{requests.utils.quote(ref)}",
                         params={"translation": config.BIBLE_TRANSLATION}, timeout=30)
        if r.status_code != 200:
            return None
        j = r.json()
        text = " ".join(j.get("text", "").split())
        return {"reference": j.get("reference", ref), "text": text} if text else None
    except Exception:
        return None


def norm(s):
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return " ".join(s.split())


def quote_matches(quote, verse_text, threshold=0.93):
    """True when the quote is (almost) word-for-word part of the verse text."""
    q, v = norm(quote), norm(verse_text)
    if not q:
        return False
    if q in v:
        return True
    qw, vw = q.split(), v.split()
    best = 0.0
    for i in range(0, max(1, len(vw) - len(qw) + 1)):
        window = " ".join(vw[i:i + len(qw)])
        best = max(best, difflib.SequenceMatcher(None, q, window).ratio())
    return best >= threshold
