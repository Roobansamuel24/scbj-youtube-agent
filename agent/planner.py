"""Turns trends + channel brief into a validated 3D Short plan (script, Veo prompts, metadata)."""
import json
import re
from datetime import datetime, timezone
from . import config, gemini, bible, trends

TRANSITIONS = ["fade", "fadewhite", "fadeblack", "dissolve", "smoothleft", "smoothright",
               "smoothup", "zoomin", "circleopen", "radial", "hblur", "slideleft", "slideup"]

BRIEF = f"""
CHANNEL: "{config.CHANNEL_NAME}" ({config.CHANNEL_HANDLE}) - faceless Christian YouTube Shorts.
MISSION: helping people return to Jesus Christ. God's love is greater than their past; nobody is
beyond forgiveness; falling doesn't mean the journey is over; repentance and faith bring a new
beginning; Jesus is always at the centre.
CENTRAL MESSAGE: "{config.CENTRAL_MESSAGE}"  TAGLINE: "{config.TAGLINE}"
AUDIENCE: young people and teenagers, Christians who feel disconnected, people struggling with
guilt, temptation, sin and faith, people searching for hope, forgiveness and purpose. Must make
sense to someone brand new to Christianity.
PILLARS (rotate): 1 Returning to Jesus; 2 Spiritual motivation (trust, God's timing, strength in
hard seasons); 3 Sin, repentance and forgiveness (temptation, mercy, learning from mistakes);
4 Bible-based messages (a verse explained simply, lessons from biblical characters, everyday
application); 5 Emotional Christian Shorts (alone, not abandoned, distant from Jesus, pray and trust).
FORMAT: Pixar-style 3D animated story Shorts with HUMAN characters only (expressive, lifelike
people, cinematic lighting), mostly modern real-life moments plus Bible stories and parables.
ONE clear message per video.
CHARACTERS: real people the viewer sees themselves in: a young adult, student, parent, worker,
someone alone in a city, etc. Vary age, gender and background across episodes. NEVER animals as
main characters (no lambs, sheep, bears, pets, talking animals). Jesus may appear as a gentle, warm figure.
EMOTION: every story must hit a feeling EVERY human knows: loneliness, guilt, shame, regret, grief,
failure, anxiety, rejection, feeling unloved, a broken relationship, the ache of being far from home,
then real comfort and hope. Show it through small, true details (a phone with no messages, an empty
dinner table, tears in a car, a dad waiting at the door), so it feels lived-in, not preachy.
VISUAL MOOD: cinematic, dramatic, hopeful; brand colours deep black, white and golden light.
VOICE: hopeful not judgmental, emotional not manipulative, biblical but easy, encouraging not
condemning, authentic and peaceful. Never imply anyone is beyond God's love. Original - avoid
generic, repetitive AI-Christian phrasing. Simple English. Never shame, never fear-based,
never invent Bible quotes, never take verses out of context or add events to Scripture.
STRUCTURE: Hook (first 1-3 s, relatable emotional line) -> struggle -> Jesus / Bible truth ->
emotional payoff -> gentle call to action (pray, reflect, comment, share).
"""

STYLE = ("Pixar-style 3D animation, cinematic lighting, soft volumetric light, shallow depth of "
         "field, highly detailed skin, hair and fabric, expressive faces and eyes, warm color grade, main subject centered in frame, vertical 9:16")


def _season():
    d = datetime.now(timezone.utc)
    m, day = d.month, d.day
    if m == 12 and day <= 25:
        return "Christmas season (Advent): nativity, Immanuel, joy, making room for Jesus."
    if (m == 12 and day > 25) or (m == 1 and day <= 10):
        return "New Year: fresh start, repentance, God's mercies are new, leaving the past."
    if m in (3, 4):
        return "Lent / Easter season (if near): the cross, resurrection, forgiveness."
    return "Ordinary season: any pillar."


AUTO_RULES = """AUTO MODE (overrides the Veo wording above): each shot becomes ONE still image that
the editor animates with slow camera moves, so veo_prompt must describe ONE strong, simple still
composition (no action sequence, no camera directions, no sound).
NO PEOPLE AT ALL - not even from behind, no silhouettes, no hands, no feet, no Jesus figure, no
shepherd. Tell the human story ONLY through places, objects, nature, weather and light, the
traces a person leaves: an unmade bed, a cold cup of coffee, a phone glowing on the floor at 3 am,
a journal with crossed-out goals, a coat on a hook, footprints in snow, an empty chair at a
dinner table, rain on a window, a door opening to warm light, a road at dawn, a cross on a hill at
sunrise, a candle in the dark, an open Bible in morning light, a lighthouse in a storm.
Jesus is present through light, the cross, an open door, or Scripture - never as a body.
character_sheets must be an empty list []. Never use words for people or body parts."""

PEOPLE_WORDS = ("man", "men", "woman", "women", "boy", "girl", "person", "people", "adult", "child",
                "kid", "figure", "silhouette", "he", "she", "his", "her", "him", "they", "hand", "hands",
                "feet", "foot", "body", "jesus", "shepherd", "someone", "student", "father", "mother")
FACE_WORDS = ("face", "faces", "eyes", "eye", "smile", "smiles", "smiling", "cheek", "cheeks", "lips",
              "mouth", "expression", "expressions", "gaze", "gazing", "tear", "tears", "tearful", "frown")


def choose_idea(trend_list, recent, feedback, mode=None):
    prompt = f"""{BRIEF}
TODAY: {datetime.now(timezone.utc):%A %d %B %Y}. SEASON: {_season()}

TRENDING SHORTS RIGHT NOW (title | views per hour):
{chr(10).join(f"- {t['title']} | {t['vph']}/h" for t in trend_list) or "- (no trend data today)"}

EPISODES WE ALREADY MADE (do not repeat topic or verse):
{chr(10).join(f"- {e.get('idea', {}).get('topic')} ({e.get('idea', {}).get('verse_ref')})" for e in recent) or "- none yet"}

OWNER FEEDBACK ON PAST EPISODES (follow it):
{chr(10).join(f"- {f}" for f in feedback[-10:]) or "- none yet"}

PRODUCTION MODE (pick one, as "mode"):
- "auto": made fully automatically from still images + camera motion. NO visible faces at all:
  people only from behind, as silhouettes, hands, feet or far away; strong symbols (an empty
  chair, rain on a window, a cross at sunrise, an unread phone, a door left open, footprints).
  Best for Bible-verse, motivation and reflective messages.
- "veo": the owner makes it by hand with Veo video; use ONLY when the story truly needs faces,
  expressions and acting. The owner's Veo quota is small, so prefer "auto" on most days.
RECENT MODES: {", ".join(e.get("production", "veo") for e in recent[-5:]) or "none"}
{('THE OWNER ASKED FOR MODE "' + mode + '" TODAY - you MUST use it.') if mode else ''}

Pick ONE strong, original idea for today's 3D Short that rides what is trending (format, emotion)
while staying 100% on our mission. The main character MUST be a human (no animals), facing a
struggle that almost everyone has felt, with a deeply emotional turn toward Jesus. Return JSON:
{{"topic": str, "angle": str (one sentence: the emotional hook idea),
  "verse_ref": str (ONE real Bible passage, 1-3 verses, e.g. "Luke 15:4-5"),
  "trend_fit": str (why this matches current trends), "characters": [str],
  "mode": "auto" or "veo"}}"""
    return gemini.generate_json(prompt, temperature=1.0)


def write_script(idea, verse, errors=None, mode="veo"):
    if verse.get("verified"):
        scripture = f'EXACT SCRIPTURE ({verse["reference"]}, World English Bible): "{verse["text"]}"'
    else:
        scripture = (f"SCRIPTURE: {verse['reference']} (World English Bible). The text could not be "
                     "fetched; quote it exactly as written in the WEB translation - it will be checked by hand.")
    fix = ""
    if errors:
        fix = "YOUR PREVIOUS ATTEMPT WAS REJECTED FOR THESE REASONS - FIX ALL:\n- " + "\n- ".join(errors)
    prompt = f"""{BRIEF}
IDEA: {json.dumps(idea, ensure_ascii=False)}
{scripture}

Write a {config.SHOTS}-shot 3D animated Short, 35-45 seconds total.
Rules:
- Exactly {config.SHOTS} shots. Each shot is ONE ~8 second video clip the owner will generate
  with Google Veo by pasting your veo_prompt into the Gemini app.
- voiceover per shot: 6-20 words, spoken slowly. Total 85-125 words.
- Shot 1 voiceover is the hook. Last shot ends with a gentle call to action.
- Exactly one shot quotes Scripture: put the quoted words in "quote" and they MUST be copied
  word-for-word from the EXACT SCRIPTURE above (a continuous part of it is fine). The same words
  appear in that shot's voiceover. Do not quote any other verse.
- character_sheet: one detailed, reusable visual description per main character
  (species/age, colours, clothing, distinctive features) for visual consistency.
- veo_prompt: fully self-contained (Veo has no memory between clips): repeat the full character
  description(s), describe setting, action, camera move, lighting, mood, ambient sound, and end
  with: "{STYLE}. No text, no subtitles, no dialogue, no speech."
- Respectful depiction: Jesus/shepherd figures kind and reverent; no gore.
- transition_out: how to cut into the NEXT shot, one of {TRANSITIONS} (last shot: "none").
  Use fadewhite for flashbacks/light moments, smooth*/zoomin for energy, dissolve for emotion.
- keywords: 1-3 words from that shot's voiceover to highlight in gold captions.
{AUTO_RULES if mode == "auto" else ""}
{fix}
Return JSON:
{{"title": str (<60 chars, emotional, include a keyword like Jesus/God/Bible),
  "description": str (2-3 lines, no hashtags), "hashtags": [3-5 str, include "#shorts"],
  "tags": [8-12 str], "pinned_comment": str,
  "character_sheets": [{{"name": str, "description": str}}],
  "quote": {{"text": str, "ref": "{verse['reference']}"}},
  "shots": [{{"voiceover": str, "veo_prompt": str, "keywords": [str], "transition_out": str}}]}}"""
    return gemini.generate_json(prompt, temperature=0.85)


ANIMALS = ("lamb", "sheep", "puppy", "dog", "cat", "kitten", "bunny", "rabbit", "fox", "bird",
           "bear", "cub", "lion", "mouse", "animal", "paw", "hoof", "hooves", "deer", "owl")


def validate(script, verse, mode="veo"):
    errs = []
    if mode == "auto":
        bad = sorted({w for sh in script.get("shots", []) for w in FACE_WORDS + PEOPLE_WORDS
                      if re.search(rf"\b{w}\b", sh.get("veo_prompt", "").lower())})
        if script.get("character_sheets"):
            errs.append("auto mode: character_sheets must be []")
        if bad:
            errs.append("auto mode: NO people or body parts at all, remove these words from veo_prompt: " + ", ".join(bad))
    chars = " ".join(f"{c.get('name', '')} {c.get('description', '')}"
                     for c in script.get("character_sheets", [])).lower()
    found = [a for a in ANIMALS if re.search(rf"\b{a}s?\b", chars)]
    if found:
        errs.append(f"characters must be humans, not animals (found: {', '.join(found)})")
    shots = script.get("shots", [])
    if len(shots) != config.SHOTS:
        errs.append(f"need exactly {config.SHOTS} shots, got {len(shots)}")
    words = sum(len(s.get("voiceover", "").split()) for s in shots)
    if not 75 <= words <= 135:
        errs.append(f"total voiceover is {words} words; must be 85-125")
    for i, s in enumerate(shots):
        n = len(s.get("voiceover", "").split())
        if n < 4 or n > 24:
            errs.append(f"shot {i+1} voiceover has {n} words; must be 6-20")
        if len(s.get("veo_prompt", "")) < 150:
            errs.append(f"shot {i+1} veo_prompt too short; make it fully self-contained")
        t = s.get("transition_out", "none")
        if i < len(shots) - 1 and t not in TRANSITIONS:
            errs.append(f"shot {i+1} transition_out '{t}' not allowed")
    q = script.get("quote", {}).get("text", "")
    if verse.get("verified"):
        if not bible.quote_matches(q, verse["text"]):
            errs.append(f'quote "{q}" is not word-for-word from the Scripture text given')
        if q and not any(bible.quote_matches(q, s.get("voiceover", ""), 0.9) or
                         bible.norm(q) in bible.norm(s.get("voiceover", "")) for s in shots):
            errs.append("the quoted words must appear exactly in one shot's voiceover")
    if len(script.get("title", "")) > 70:
        errs.append("title too long")
    return errs


def make_plan(recent, feedback, mode=None):
    trend_list = trends.trending()
    idea = choose_idea(trend_list, recent, feedback, mode)
    mode = mode or (idea.get("mode") if idea.get("mode") in ("auto", "veo") else "auto")
    v = bible.fetch(idea["verse_ref"])
    verse = {"reference": idea["verse_ref"], "text": "", "verified": False}
    if v:
        verse = {**v, "verified": True}
    errors = None
    for _ in range(3):
        script = write_script(idea, verse, errors, mode)
        errors = validate(script, verse, mode)
        if not errors:
            break
    return {"idea": idea, "verse": verse, "script": script, "production": mode, "trends": trend_list[:8],
            "validation_errors": errors or []}
