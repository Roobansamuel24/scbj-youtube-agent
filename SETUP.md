# Still Coming Back Jesus: YouTube Agent setup (100% free)

**How it works every day**
1. **08:00 India time:** the agent checks YouTube trends, writes a 3D Short, checks the Bible verse, and sends you on Telegram the script plus **6 Veo prompts**.
2. **You (about 10 min):** paste each prompt into the **Gemini app → Video** (your Pro plan) or **labs.google/flow** (portrait 9:16), then send the 6 clips back to the bot **in order**.
3. **The agent:** within about 30 min it adds the voiceover, music, trending transitions and captions, then sends you the **preview**.
4. **You:** tap **✅ Approve & post**, **🔁 Re-edit** or **❌ Reject**. If you reject, tell it why and it learns from your feedback.
5. **The agent:** uploads to YouTube and reminds you which comment to pin.

Nothing is ever posted without your Approve. Every key stays in GitHub's encrypted *Secrets*. Never paste a key into a chat.

---

## Step 1: Telegram bot (2 min)
1. In Telegram, open **@BotFather** → send `/newbot` → choose a name (e.g. *SCBJ Agent*) and a username ending in `bot`.
2. BotFather gives you a **token**. Save it for Step 5 as `TELEGRAM_BOT_TOKEN`.
3. Open your new bot and press **Start**. (You get your chat id in Step 6.)

## Step 2: Gemini API key, free tier (2 min)
1. Go to **aistudio.google.com** → *Get API key* → *Create API key*.
2. **Do not add billing.** The free tier is enough for writing scripts. Save the key as `GEMINI_API_KEY`.

## Step 3: YouTube API, free (10 min)
1. Go to **console.cloud.google.com** → create a project, e.g. `scbj-agent`.
2. *APIs & Services → Library →* enable **YouTube Data API v3**.
3. *Credentials → Create credentials → API key*. Save it as `YOUTUBE_API_KEY` (used for trend research).
4. *OAuth consent screen:* choose External, fill in the app name and your email, and add yourself as a test user. Then click **Publish app**. Otherwise posting stops working after 7 days.
5. *Credentials → Create credentials → OAuth client ID → Web application.* Under *Authorized redirect URIs* add `https://developers.google.com/oauthplayground`. Save the **Client ID** (`YT_CLIENT_ID`) and **Client secret** (`YT_CLIENT_SECRET`).
6. Open **developers.google.com/oauthplayground** → ⚙️ (top right) → tick *Use your own OAuth credentials* → paste the client ID and secret.
   In the scope box type `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl` → **Authorize APIs** → sign in with the **channel's** Google account → **Exchange authorization code for tokens** → copy the **Refresh token** (`YT_REFRESH_TOKEN`).

> New API projects can upload **private** videos only, until Google reviews them. After posting, open YouTube Studio and switch the video to Public. To remove that step, apply for the free review: search "YouTube API Services Audit and Quota Extension Form". Once you're approved, set the variable `YOUTUBE_PRIVACY` to `public`.

## Step 4: GitHub (2 min)
Create a free account at github.com. Claude creates the repository and pushes the agent's code into it.

## Step 5: Add secrets in GitHub
Repository → **Settings → Secrets and variables → Actions → New repository secret**. Add each one:

| Name | From |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Step 1 |
| `GEMINI_API_KEY` | Step 2 |
| `YOUTUBE_API_KEY` | Step 3.3 |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET` | Step 3.5 |
| `YT_REFRESH_TOKEN` | Step 3.6 |
| `TELEGRAM_CHAT_ID` | Step 6 |

Optional *Variables* tab: `KOKORO_VOICE` (default `af_heart`; male voices are e.g. `am_michael`, `bm_george`), `YOUTUBE_PRIVACY` (`private`/`public`), `GEMINI_MODEL`.

## Step 6: Get your chat id and start
1. GitHub → **Actions** tab → enable workflows if asked.
2. Send `/start` to your bot, then run **Poll Telegram** (*Run workflow*). The bot replies with your chat id. Add it as the `TELEGRAM_CHAT_ID` secret.
3. Run **Daily plan** once by hand. Your first script and Veo prompts arrive on Telegram. 🎉

---

## Bot commands
`/status` shows progress · `/new` gives a different idea now · `/resetclips` lets you resend the clips · `/rebuild` re-edits the same clips

## Tips
- Send clips as normal **videos**, not files. Each must be under 20 MB, which Telegram's compression handles.
- Put your own background tracks (e.g. from the YouTube Audio Library) in `assets/music/`. Otherwise the agent composes a soft piano pad.
- Timing: the bot checks Telegram **every 30 minutes**, so a preview can take up to about 40 min. If the repository is public, you can change `*/30` to `*/10` in `.github/workflows/poll.yml`.
- Bible verses use the **World English Bible**, which is public domain. Every quote is checked word for word automatically.

## What it costs
₹0. Everything uses free tiers: GitHub Actions (about 1,700 of the 2,000 free minutes a month for a private repository), the Gemini API free tier, the YouTube Data API's free quota, the Telegram Bot API, Kokoro voice (open source) and FFmpeg. Veo clips come from your existing Gemini Pro plan.
