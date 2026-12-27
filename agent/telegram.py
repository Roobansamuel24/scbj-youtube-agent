"""Minimal Telegram Bot API client (free; uses long-poll getUpdates, no server needed)."""
import json
import requests
from . import config

API = "https://api.telegram.org"


def _url(method):
    return f"{API}/bot{config.TELEGRAM_BOT_TOKEN}/{method}"


def call(method, http_timeout=60, files=None, **params):
    if files:
        data = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}
        r = requests.post(_url(method), data=data, files=files, timeout=http_timeout)
    else:
        r = requests.post(_url(method), json=params, timeout=http_timeout)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {j.get('description')}")
    return j["result"]


def send(text, chat_id=None, buttons=None, html=True):
    params = {"chat_id": chat_id or config.TELEGRAM_CHAT_ID, "text": text[:4090],
              "disable_web_page_preview": True}
    if html:
        params["parse_mode"] = "HTML"
    if buttons:
        params["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row]
                                                      for row in buttons]}
    return call("sendMessage", **params)


def send_video(path, caption="", buttons=None):
    params = {"chat_id": config.TELEGRAM_CHAT_ID, "caption": caption[:1000], "parse_mode": "HTML",
              "supports_streaming": "true"}
    if buttons:
        params["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row]
                                                      for row in buttons]}
    with open(path, "rb") as f:
        return call("sendVideo", http_timeout=300, files={"video": f}, **params)


def answer_callback(cb_id, text=""):
    try:
        call("answerCallbackQuery", callback_query_id=cb_id, text=text)
    except Exception:
        pass


def updates(offset, wait=0):
    """wait > 0 long-polls: Telegram holds the request open until a message arrives (or wait seconds)."""
    return call("getUpdates", http_timeout=wait + 30, timeout=wait, offset=offset,
                allowed_updates=["message", "callback_query"])


def download(file_id, dest):
    """Bot API downloads are limited to 20 MB per file."""
    info = call("getFile", file_id=file_id)
    r = requests.get(f"{API}/file/bot{config.TELEGRAM_BOT_TOKEN}/{info['file_path']}", timeout=300)
    r.raise_for_status()
    with open(dest, "wb") as f:
        f.write(r.content)
    return dest


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
