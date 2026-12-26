"""Uploads a finished Short with the free YouTube Data API (OAuth refresh token)."""
import json
import requests
from . import config


def access_token():
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": config.YT_CLIENT_ID, "client_secret": config.YT_CLIENT_SECRET,
        "refresh_token": config.YT_REFRESH_TOKEN, "grant_type": "refresh_token"})
    if r.status_code != 200:
        raise RuntimeError(f"YouTube sign-in failed ({r.status_code}): {r.text[:300]}")
    return r.json()["access_token"]


def upload(path, script):
    tok = access_token()
    desc = (script.get("description", "").strip() + "\n\n"
            f"📖 {script.get('quote', {}).get('ref', '')} (World English Bible)\n\n"
            f"{config.TAGLINE}\nSubscribe for a new Short every day.\n\n"
            + " ".join(script.get("hashtags", [])))
    title = script["title"][:95]
    if "#shorts" not in title.lower() and len(title) < 88:
        title += " #shorts"
    body = {
        "snippet": {"title": title, "description": desc[:4900], "tags": script.get("tags", [])[:15],
                    "categoryId": config.YOUTUBE_CATEGORY, "defaultLanguage": "en",
                    "defaultAudioLanguage": "en"},
        "status": {"privacyStatus": config.YOUTUBE_PRIVACY, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": config.DECLARE_SYNTHETIC},
    }
    r = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4"}, data=json.dumps(body), timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"YouTube upload start failed ({r.status_code}): {r.text[:400]}")
    with open(path, "rb") as f:
        r2 = requests.put(r.headers["Location"], data=f, timeout=900,
                          headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"})
    if r2.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload failed ({r2.status_code}): {r2.text[:400]}")
    vid = r2.json()["id"]
    if script.get("pinned_comment"):
        try:  # posts the comment; pinning itself must be done in the YouTube app (API has no pin)
            requests.post("https://www.googleapis.com/youtube/v3/commentThreads?part=snippet", timeout=30,
                          headers={"Authorization": f"Bearer {tok}"},
                          json={"snippet": {"videoId": vid, "topLevelComment": {
                              "snippet": {"textOriginal": script["pinned_comment"]}}}})
        except Exception as e:
            print("comment failed:", e)
    return vid
