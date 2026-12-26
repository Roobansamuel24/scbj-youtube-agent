"""Finds what is trending in faith / 3D-animation Shorts with the free YouTube Data API."""
from datetime import datetime, timedelta, timezone
import requests
from . import config

API = "https://www.googleapis.com/youtube/v3"
QUERIES = ["jesus 3d animation shorts", "bible story animation shorts",
           "christian shorts jesus", "3d ai animation story shorts"]


def _views_per_hour(published, views):
    t = datetime.fromisoformat(published.replace("Z", "+00:00"))
    hours = max(1.0, (datetime.now(timezone.utc) - t).total_seconds() / 3600)
    return views / hours


def trending(max_items=15):
    """Return top recent Shorts as dicts (title, channel, views, vph, tags). Empty list on failure."""
    if not config.YOUTUBE_API_KEY:
        return []
    after = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = []
    try:
        for q in QUERIES:  # 100 quota units each, of 10,000 free per day
            r = requests.get(f"{API}/search", timeout=30, params={
                "key": config.YOUTUBE_API_KEY, "part": "id", "q": q, "type": "video",
                "videoDuration": "short", "order": "viewCount", "publishedAfter": after,
                "maxResults": 15, "relevanceLanguage": "en"})
            r.raise_for_status()
            ids += [i["id"]["videoId"] for i in r.json().get("items", [])]
        ids = list(dict.fromkeys(ids))[:50]
        if not ids:
            return []
        r = requests.get(f"{API}/videos", timeout=30, params={
            "key": config.YOUTUBE_API_KEY, "part": "snippet,statistics", "id": ",".join(ids)})
        r.raise_for_status()
        out = []
        for v in r.json().get("items", []):
            views = int(v.get("statistics", {}).get("viewCount", 0))
            sn = v["snippet"]
            out.append({"title": sn["title"], "channel": sn["channelTitle"], "views": views,
                        "vph": round(_views_per_hour(sn["publishedAt"], views)),
                        "tags": sn.get("tags", [])[:8]})
        out.sort(key=lambda x: x["vph"], reverse=True)
        return out[:max_items]
    except Exception as e:
        print("trend lookup failed:", e)
        return []
