"""Always-on mode: one GitHub Actions run stays awake for ~5.5 hours, answering Telegram within
seconds (long-poll), building/publishing on demand and sending the daily script at PLAN_TIME.
The workflow then starts the next run, so the bot is effectively online 24/7 (free on public repos)."""
import subprocess
import time
import traceback
import requests
from datetime import datetime
from zoneinfo import ZoneInfo
from . import config, state
from .main import run, do_poll, do_plan
from . import telegram as tg

PULL_EVERY = 300
ALERT_AFTER = 8   # ~5+ minutes of consecutive failures


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def save(label):
    r = sh("bash", ".github/workflows/_commit.sh", label)
    if r.returncode:
        print("state save failed:", r.stdout[-300:], r.stderr[-300:])


def plan_due():
    now = datetime.now(ZoneInfo(config.TIMEZONE))
    hh, mm = (int(x) for x in config.PLAN_TIME.split(":"))
    if (now.hour, now.minute) < (hh, mm):
        return None
    today = now.date().isoformat()
    return None if state.load().get("last_plan_date") == today else today


def main():
    end = time.time() + config.LOOP_MINUTES * 60
    last_pull = 0
    net_fails = 0
    last_err = [None, 0]
    print(f"always-on until {time.strftime('%H:%M UTC', time.gmtime(end))}; daily script at "
          f"{config.PLAN_TIME} {config.TIMEZONE}")
    while time.time() < end:
        if time.time() - last_pull > PULL_EVERY:
            r = sh("git", "pull", "--rebase", "-q")
            if r.returncode:
                print("git pull failed:", r.stderr[-300:])
            last_pull = time.time()
        wait = int(max(1, min(50, end - time.time())))
        nxt = None
        try:
            nxt = do_poll(wait=wait)
            if net_fails >= ALERT_AFTER:
                tg.send("✅ Connection to Telegram is back. All good.")
            net_fails = 0
        except (requests.ConnectionError, requests.Timeout) as e:
            # short network blips between GitHub and Telegram: retry quietly, alert only if it lasts
            net_fails += 1
            print(f"network blip #{net_fails}: {e}")
            if net_fails == ALERT_AFTER:
                try:
                    tg.send("⚠️ I've had trouble reaching Telegram for a few minutes. I'll keep retrying.")
                except Exception:
                    pass
            time.sleep(min(60, 5 * net_fails))
            continue
        except Exception as e:
            traceback.print_exc()
            msg = str(e)[:400]
            if msg != last_err[0] or time.time() - last_err[1] > 3600:   # same error: at most hourly
                try:
                    tg.send(f"⚠️ Agent error during <b>poll</b>: {tg.esc(msg)}")
                except Exception:
                    pass
                last_err[:] = [msg, time.time()]
            time.sleep(20)
        if nxt in ("build", "publish"):
            save("poll")
            run(nxt)
        pend = state.load().get("pending_plan")
        if pend:
            s = state.load()
            s.pop("pending_plan", None)
            state.save(s)
            run("plan", lambda: do_plan(force=True, mode=pend if pend in ("auto", "veo") else None))
        day = plan_due()
        if day:
            s = state.load()
            s["last_plan_date"] = day
            state.save(s)
            run("plan")
        save("loop")
    print("loop finished")


if __name__ == "__main__":
    main()
