"""Publishes the finished video as an Instagram Reel with the free Instagram API (Instagram Login).
Uses a resumable upload, so the video never needs a public URL. Needs one secret: IG_ACCESS_TOKEN."""
import os
import time
import requests
from . import config

GRAPH = f"https://graph.instagram.com/{config.IG_GRAPH_VERSION}"
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{config.IG_GRAPH_VERSION}"


def _check(r, what):
    if r.status_code >= 400:
        try:
            err = r.json().get("error", {})
            msg = err.get("error_user_msg") or err.get("message") or r.text
        except ValueError:
            msg = r.text
        raise RuntimeError(f"Instagram {what} failed ({r.status_code}): {str(msg)[:300]}")
    return r.json()


def me(token=None):
    token = token or config.IG_ACCESS_TOKEN
    return _check(requests.get(f"{GRAPH}/me", timeout=30, params={
        "fields": "user_id,username,account_type", "access_token": token}), "sign-in")


def refresh():
    """Extend the 60-day token. Returns days left (or None if refresh wasn't possible)."""
    r = requests.get("https://graph.instagram.com/refresh_access_token", timeout=30, params={
        "grant_type": "ig_refresh_token", "access_token": config.IG_ACCESS_TOKEN})
    if r.status_code != 200:
        return None
    d = r.json()
    same = d.get("access_token") == config.IG_ACCESS_TOKEN
    return round(d.get("expires_in", 0) / 86400) if same else -1


def publish(path, caption, thumb_ms=None):
    token = config.IG_ACCESS_TOKEN
    uid = me(token)["user_id"]
    params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200],
              "share_to_feed": "true", "access_token": token}
    if thumb_ms:
        params["thumb_offset"] = str(int(thumb_ms))
    cid = _check(requests.post(f"{GRAPH}/{uid}/media", timeout=60, data=params), "create Reel")["id"]
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        _check(requests.post(f"{RUPLOAD}/{cid}", timeout=600, data=f, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)}), "video upload")
    for _ in range(60):                     # wait up to ~10 min for Instagram to process
        st = _check(requests.get(f"{GRAPH}/{cid}", timeout=30, params={
            "fields": "status_code,status", "access_token": token}), "status check")
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't process the video: {st.get('status')}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram is still processing the video after 10 minutes.")
    mid = _check(requests.post(f"{GRAPH}/{uid}/media_publish", timeout=60, data={
        "creation_id": cid, "access_token": token}), "publish")["id"]
    info = _check(requests.get(f"{GRAPH}/{mid}", timeout=30, params={
        "fields": "permalink", "access_token": token}), "link lookup")
    return info.get("permalink", "")


def check():
    from . import telegram as tg
    if not config.IG_ACCESS_TOKEN:
        raise SystemExit("SCBJ_IG_ACCESS_TOKEN secret is missing.")
    m = me()
    days = refresh()
    msg = f"✅ Instagram connected: <b>@{tg.esc(m.get('username', '?'))}</b> ({m.get('account_type', '')})."
    if m.get("account_type") not in ("BUSINESS", "MEDIA_CREATOR", "CREATOR"):
        msg += "\n⚠️ Switch it to a Professional (Creator) account, or Reels can't be posted."
    if days and days > 0:
        msg += f"\n🔑 Token valid for about {days} days (the agent keeps extending it)."
    print(msg)
    tg.send(msg)
