"""Entry point.  python -m agent.main plan | poll | build
plan  - daily: research trends, write + validate a 3D Short, send Veo prompts to Telegram
poll  - every N minutes: read Telegram (clips, buttons, commands); flags when a build is needed
build - edit the video from the received clips and send the preview for approval
"""
import os
import sys
import time
import traceback
from datetime import datetime, timezone
from . import config, state, telegram as tg

esc = tg.esc


def gh_output(key, value):
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            f.write(f"{key}={value}\n")


# ---------------------------------------------------------------- plan
def send_plan(ep):
    sc, idea, verse = ep["script"], ep["idea"], ep["verse"]
    warn = ""
    if not verse.get("verified"):
        warn = "\n⚠️ <b>Verse could not be auto-checked</b>. Please confirm the quote on BibleGateway.\n"
    if ep.get("validation_errors"):
        warn += "\n⚠️ Script checks not fully passed: " + esc("; ".join(ep["validation_errors"])) + "\n"
    script_txt = "\n".join(f"{i + 1}. {esc(s['voiceover'])}" for i, s in enumerate(sc["shots"]))
    tg.send(f"🎬 <b>New 3D Short ready to produce</b>  ({esc(ep['id'])})\n\n"
            f"<b>{esc(sc['title'])}</b>\n💡 {esc(idea.get('angle', ''))}\n"
            f"📈 Trend fit: {esc(idea.get('trend_fit', ''))}\n"
            f"📖 {esc(verse['reference'])}: “{esc(sc.get('quote', {}).get('text', ''))}”\n{warn}\n"
            f"<b>Voiceover</b>\n{script_txt}")
    for i, s in enumerate(sc["shots"]):
        tg.send(f"🎥 <b>Shot {i + 1}/{len(sc['shots'])}</b>: paste into Gemini → Video (Veo), 9:16\n\n"
                f"<code>{esc(s['veo_prompt'])}</code>")
    tg.send("👉 In the Gemini app choose <b>Videos</b>, portrait 9:16. Send me either "
            f"<b>{len(sc['shots'])} clips in order</b>, or <b>one long full-story video</b> (25 s+), "
            "which I'll use as the whole Short.\n"
            "Commands: /status · /resetclips · /new (different idea) · /auto (faceless, automatic)")


def do_plan(force=False, mode=None):
    s = state.load()
    cur = state.load_ep(s.get("current"))
    if cur and cur["status"] in ("awaiting_clips", "awaiting_approval") and not force:
        n = len(cur.get("clips", []))
        tg.send(f"⏰ Reminder: today's Short is still waiting ({esc(cur['script']['title'])}). "
                + (f"Clips received: {n}/{len(cur['script']['shots'])}." if cur["status"] == "awaiting_clips"
                   else "Preview is waiting for your approval."))
        return
    from . import planner
    tg.send("🔎 Researching trends and writing today's Short…")
    plan = planner.make_plan(state.recent_episodes(), s.get("feedback", []), mode)
    eid = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    auto = plan.get("production") == "auto"
    ep = {"id": eid, "status": "building" if auto else "awaiting_clips", "created": state.now_iso(),
          "clips": [], **plan}
    state.save_ep(ep)
    s["current"] = eid
    state.save(s)
    if auto:
        send_plan_auto(ep)
    else:
        send_plan(ep)


def send_plan_auto(ep):
    sc, verse = ep["script"], ep["verse"]
    script_txt = "\n".join(f"{i + 1}. {esc(x['voiceover'])}" for i, x in enumerate(sc["shots"]))
    tg.send(f"🤖 <b>Today's Short is faceless, so I'm making it automatically</b>  ({esc(ep['id'])})\n\n"
            f"<b>{esc(sc['title'])}</b>\n💡 {esc(ep['idea'].get('angle', ''))}\n"
            f"📖 {esc(verse['reference'])}: “{esc(sc.get('quote', {}).get('text', ''))}”\n\n"
            f"<b>Voiceover</b>\n{script_txt}\n\n"
            "⏳ The preview arrives in about 10 minutes. Nothing for you to do until then.\n"
            "Want a Veo version with faces instead? Send /veo")


# ---------------------------------------------------------------- poll
def handle_text(s, ep, text):
    t = text.strip()
    cmd = t.split()[0].lower() if t else ""
    if cmd == "/start":
        tg.send("👋 Your agent is connected.")
    elif cmd == "/status":
        if not ep:
            tg.send("No episode in progress. Send /new to create one.")
        else:
            tg.send(f"📋 {esc(ep['script']['title'])}\nStatus: {ep['status']}\n"
                    f"Clips: {len(ep.get('clips', []))}/{len(ep['script']['shots'])}")
    elif cmd == "/resetclips" and ep:
        ep["clips"], ep["status"] = [], "awaiting_clips"
        state.save_ep(ep)
        tg.send("🧹 Clips cleared. Send them again in order.")
    elif cmd == "/new":
        return "plan"
    elif cmd == "/auto":
        tg.send("🤖 OK, writing a new faceless episode that I'll make automatically…")
        return "plan_auto"
    elif cmd == "/veo":
        tg.send("🎥 OK, writing a new episode with characters for you to make in Gemini (Veo)…")
        return "plan_veo"
    elif cmd == "/rebuild" and ep and ep.get("production") == "auto":
        ep["status"], ep["retry_at"], ep["build_tries"] = "building", 0, 0
        state.save_ep(ep)
        tg.send("🔁 Making it again now…")
        return "build"
    elif cmd == "/rebuild" and ep and ep.get("clips"):
        ep["status"] = "building"
        state.save_ep(ep)
        return "build"
    elif ep and ep.get("status") == "awaiting_feedback":
        s.setdefault("feedback", []).append(f"{ep['script']['title']}: {t}")
        ep["status"] = "rejected"
        ep["feedback"] = t
        state.save_ep(ep)
        tg.send("🙏 Thanks, I'll use that feedback in future episodes. Send /new for a new idea now, "
                "or /resetclips to resend clips for this one.")
    else:
        tg.send("Commands: /status · /new · /auto (faceless, made automatically) · /veo (with faces, you make it in Gemini) · /resetclips · /rebuild")
    return None


def handle_callback(s, ep, cb):
    tg.answer_callback(cb["id"])
    action, _, eid = cb.get("data", "").partition(":")
    if not ep or ep["id"] != eid:
        tg.send("That button belongs to an older episode.")
        return None
    if action == "approve" and ep["status"] == "awaiting_approval":
        ep["status"] = "approved"
        state.save_ep(ep)
        return "publish"
    if action == "reject":
        ep["status"] = "awaiting_feedback"
        state.save_ep(ep)
        tg.send("❌ Rejected. What should change? (Reply with a sentence; I'll learn from it.)")
    if action == "igdone":
        ep["ig_pending"] = False
        state.save_ep(ep)
        tg.send("🙌 Great, it's on both platforms. See you at tomorrow's script!")
        return None
    if action == "rebuild":
        ep["status"], ep["retry_at"] = "building", 0
        state.save_ep(ep)
        return "build"
    return None


def do_poll(wait=0):
    s = state.load()
    next_action = None
    me = tg.call("getMe")
    ups = tg.updates(s.get("telegram_offset", 0), wait=wait)
    print(f"bot: @{me.get('username')} | new messages: {len(ups)} | chat id set: {bool(config.TELEGRAM_CHAT_ID)}")
    for u in ups:
        s["telegram_offset"] = u["update_id"] + 1
        msg = u.get("message")
        cb = u.get("callback_query")
        chat = str((msg or {}).get("chat", {}).get("id") or (cb or {}).get("message", {}).get("chat", {}).get("id"))
        if chat != str(config.TELEGRAM_CHAT_ID):
            print("message from chat", chat, "(not the owner chat)")
            if msg and (msg.get("text", "").startswith("/start") or not config.TELEGRAM_CHAT_ID):
                tg.send(f"Your chat id is {chat}. Put it in the TELEGRAM_CHAT_ID secret.", chat_id=chat)
            continue
        ep = state.load_ep(s.get("current"))
        if cb:
            next_action = handle_callback(s, ep, cb) or next_action
            continue
        media = msg.get("video") or msg.get("animation") or (
            msg.get("document") if str(msg.get("document", {}).get("mime_type", "")).startswith("video") else None)
        if media:
            if not ep or ep["status"] != "awaiting_clips":
                tg.send("I'm not waiting for clips right now. Send /new to start an episode.")
                continue
            need = len(ep["script"]["shots"])
            if media.get("file_size", 0) > 20_000_000:
                tg.send("⚠️ That clip is over 20 MB (Telegram bot limit). Send it as a normal video so Telegram compresses it.")
                continue
            if media.get("duration", 0) >= 25 and not ep["clips"]:
                ep["clips"], ep["mode"], ep["status"] = [media["file_id"]], "full", "building"
                tg.send(f"✅ Got a full-story video ({media.get('duration')}s). I'll use it as the whole Short "
                        "and add voiceover, captions and music now…")
                next_action = "build"
                state.save_ep(ep)
                continue
            ep["clips"].append(media["file_id"])
            ep["mode"] = "shots"
            got = len(ep["clips"])
            if got >= need:
                ep["clips"] = ep["clips"][:need]
                ep["status"] = "building"
                tg.send(f"✅ All {need} clips received. Editing your Short now (about 5-10 min)…")
                next_action = "build"
            else:
                tg.send(f"👍 Clip {got}/{need} received.")
            state.save_ep(ep)
        elif msg.get("text"):
            next_action = handle_text(s, ep, msg["text"]) or next_action
    state.save(s)
    ep = state.load_ep(s.get("current"))
    check_ig_reminder(ep)
    if ep and ep["status"] in ("building", "approved") and not next_action:
        if ep["status"] == "approved":
            next_action = "publish"
        elif time.time() >= ep.get("retry_at", 0):
            next_action = "build"
    if next_action in ("plan", "plan_auto", "plan_veo"):
        do_plan(force=True, mode={"plan_auto": "auto", "plan_veo": "veo"}.get(next_action))
        next_action = None
    gh_output("next", next_action or "none")
    print("next:", next_action)
    return next_action


# ---------------------------------------------------------------- build / publish
def render(ep):
    from . import editor
    work = config.WORK / ep["id"]
    work.mkdir(parents=True, exist_ok=True)
    if ep.get("production") == "auto" and not ep.get("clips"):
        from . import stills
        try:
            clips, used = stills.make_clips(ep, work)
        except stills.ImageServiceBusy as e:
            ep["build_tries"] = ep.get("build_tries", 0) + 1
            if ep["build_tries"] < 3:
                ep["status"], ep["retry_at"] = "building", time.time() + 30 * 60
                state.save_ep(ep)
                if ep["build_tries"] == 1:
                    tg.send(f"⏳ {esc(str(e))}. Finished images are kept; I'll try again in 30 minutes "
                            "automatically.")
                return None, None
            ep["production"], ep["status"] = "veo", "awaiting_clips"
            state.save_ep(ep)
            tg.send("🙋 The free image service stayed busy for over an hour, so today's video moves to "
                    "<b>Gemini (Veo)</b>. Here are the prompts:")
            send_plan(ep)
            return None, None
        except stills.PeopleInImages as e:
            ep["production"], ep["status"] = "veo", "awaiting_clips"
            state.save_ep(ep)
            tg.send(f"🙋 The free images kept showing people ({esc(str(e))}), so this one moves to "
                    "<b>Gemini (Veo)</b>. Here are the prompts:")
            send_plan(ep)
            return None, None
        ep["image_sources"] = used
        return editor.build(ep, clips, work)
    clips = [tg.download(fid, work / f"clip_{i}.mp4") for i, fid in enumerate(ep["clips"])]
    if ep.get("mode") == "full" or len(clips) == 1:
        out, dur = editor.build_full(ep, clips[0], work)
    else:
        out, dur = editor.build(ep, clips, work)
    return out, dur


def do_build():
    s = state.load()
    ep = state.load_ep(s.get("current"))
    if not ep or ep["status"] not in ("building",):
        print("nothing to build")
        return
    out, dur = render(ep)
    if out is None:
        return
    sc = ep["script"]
    res = tg.send_video(out, caption=f"🎬 <b>{esc(sc['title'])}</b>\n{dur:.0f}s · review and choose:",
                        buttons=[[("✅ Approve & post", f"approve:{ep['id']}")],
                                 [("🔁 Re-edit", f"rebuild:{ep['id']}"), ("❌ Reject", f"reject:{ep['id']}")]])
    ep["preview_file_id"] = res.get("video", {}).get("file_id")
    ep["duration"] = round(dur, 2)
    ep["status"] = "awaiting_approval"
    state.save_ep(ep)


def do_publish():
    from . import youtube
    s = state.load()
    ep = state.load_ep(s.get("current"))
    if not ep or ep["status"] != "approved":
        print("nothing to publish")
        return
    work = config.WORK / ep["id"]
    work.mkdir(parents=True, exist_ok=True)
    path = work / "final.mp4"
    try:
        tg.download(ep["preview_file_id"], path)
    except Exception:
        path, _ = render(ep)
    if not (config.YT_CLIENT_ID and config.YT_REFRESH_TOKEN):
        tg.send("✅ Approved. YouTube posting isn't set up yet, so upload the preview above yourself. "
                "Copy-ready captions below 👇")
        ep["status"] = "posted_manually"
    else:
        vid = youtube.upload(path, ep["script"])
        ep["youtube_id"], ep["status"] = vid, "posted"
        note = ""
        if config.YOUTUBE_PRIVACY == "private":
            note = ("\n🔒 Uploaded as <b>private</b>. Open YouTube Studio and set it to Public "
                    "(or set YOUTUBE_PRIVACY=public once your API project is verified).")
        tg.send(f"🚀 Uploaded! https://youtube.com/shorts/{vid}{note}\n"
                f"📌 Pin this comment: {esc(ep['script'].get('pinned_comment', ''))}")
    if config.IG_ACCESS_TOKEN:
        post_instagram(ep, path)
    send_captions(ep["script"], skip_ig=bool(ep.get("instagram_url")))
    if not ep.get("instagram_url"):
        ep["ig_pending"], ep["ig_reminders"], ep["ig_last"] = True, 0, time.time()
        ig_reminder(ep, first=True)
    state.save_ep(ep)


IG_REMIND_EVERY_H = 3
IG_MAX_REMINDERS = 3


def ig_reminder(ep, first=False):
    text = ("📸 <b>Now post it on Instagram</b> as a Reel: save the video above, then paste the "
            "Instagram caption. Tap the button when it's done." if first else
            "⏰ Reminder: today's video isn't on Instagram yet. Save the video above, post it as a "
            "Reel with the Instagram caption, then tap the button.")
    tg.send(text, buttons=[[("✅ Posted on Instagram", f"igdone:{ep['id']}")]])


def check_ig_reminder(ep):
    if not ep or not ep.get("ig_pending"):
        return
    if ep.get("ig_reminders", 0) >= IG_MAX_REMINDERS:
        return
    if time.time() - ep.get("ig_last", 0) < IG_REMIND_EVERY_H * 3600:
        return
    ig_reminder(ep)
    ep["ig_reminders"] = ep.get("ig_reminders", 0) + 1
    ep["ig_last"] = time.time()
    state.save_ep(ep)


def post_instagram(ep, path):
    from . import instagram, captions
    try:
        dur = float(ep.get("duration") or 40)
        url = instagram.publish(path, captions.instagram(ep["script"]), thumb_ms=dur * 0.45 * 1000)
        ep["instagram_url"] = url
        tg.send(f"📸 Posted to Instagram as a Reel! {url}")
        days = instagram.refresh()
        if days == -1 or (days is not None and days < 10):
            tg.send("🔑 Your Instagram token needs renewing soon: Meta developer dashboard → your app → "
                    "Instagram → API setup → Generate token, then update the SCBJ_IG_ACCESS_TOKEN secret.")
    except Exception as e:
        tg.send(f"⚠️ Instagram posting failed: {esc(str(e))[:300]}\nPost it manually with the caption below.")


def do_igpost():
    """Post the current episode's approved preview to Instagram (used once YouTube is already done)."""
    s = state.load()
    ep = state.load_ep(s.get("current"))
    if not ep or not ep.get("preview_file_id"):
        raise SystemExit("No finished video to post.")
    if ep.get("instagram_url"):
        print("already on Instagram:", ep["instagram_url"])
        return
    work = config.WORK / ep["id"]
    work.mkdir(parents=True, exist_ok=True)
    path = tg.download(ep["preview_file_id"], work / "final.mp4")
    post_instagram(ep, path)
    state.save_ep(ep)


def send_captions(sc, skip_ig=False):
    from . import captions
    t, d = captions.youtube(sc)
    tg.send(f"▶️ <b>YouTube title</b>\n<code>{esc(t)}</code>")
    tg.send(f"▶️ <b>YouTube description</b>\n<code>{esc(d)}</code>")
    if not skip_ig:
        tg.send(f"📸 <b>Instagram caption</b>\n<code>{esc(captions.instagram(sc))}</code>")
    tg.send(f"📌 <b>Pin this comment (both apps)</b>\n<code>{esc(sc.get('pinned_comment', ''))}</code>")


COMMANDS = {
    "plan": lambda: do_plan(), "poll": lambda: do_poll(), "build": lambda: do_build(),
    "publish": lambda: do_publish(), "igpost": lambda: do_igpost(),
    "ytcheck": lambda: __import__("agent.youtube", fromlist=["check"]).check(),
    "igcheck": lambda: __import__("agent.instagram", fromlist=["check"]).check(),
    "sendplan": lambda: send_plan(state.load_ep(state.load()["current"])),
    "captions": lambda: send_captions(state.load_ep(state.load()["current"])["script"]),
}


def run(cmd, fn=None):
    """Run one step; on failure tell the owner and put the episode back in a safe state.
    Returns (ok, result)."""
    try:
        return True, (fn or COMMANDS[cmd])()
    except Exception as e:
        traceback.print_exc()
        try:
            tg.send(f"⚠️ Agent error during <b>{cmd}</b>: {esc(str(e)[:600])}")
        except Exception:
            pass
        try:
            s = state.load()
            ep = state.load_ep(s.get("current"))
            if ep and cmd == "build" and ep["status"] == "building":
                ep["status"] = "build_failed"
                state.save_ep(ep)
                tg.send("Send /rebuild to try the edit again, or /resetclips to resend clips.")
            if ep and cmd == "publish" and ep["status"] == "approved":
                ep["status"] = "awaiting_approval"
                state.save_ep(ep)
                tg.send("Posting failed. Fix the issue above, then tap ✅ Approve on the preview again.")
        except Exception:
            traceback.print_exc()
        return False, None


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "poll"
    if not config.TELEGRAM_BOT_TOKEN:
        print("::error::TELEGRAM_BOT_TOKEN secret is empty. Add it under Settings > Secrets and "
              "variables > Actions > Secrets tab > 'New repository secret' (not Variables/Environments).")
        sys.exit(1)
    ok, _ = run(cmd)
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
