"""Assembles Veo clips + narration + music into a finished 1080x1920 Short with FFmpeg:
trending transitions (xfade), word-group captions with gold highlights, grade, loudness."""
import json
import re
import subprocess
from pathlib import Path
from . import config, voice, music, outro

W, H, FPS = 1080, 1920, 30
XF = {"fadewhite": 0.35, "fadeblack": 0.5, "dissolve": 0.8, "fade": 0.6}
GOLD = r"{\c&H63C0F2&}"
WHITE = r"{\c&HFFFFFF&}"
MAX_MB = 19.0  # Telegram bots can download files up to 20 MB


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(map(str, cmd))[:300]}\n{p.stderr[-2000:]}")
    return p.stdout


def probe(path):
    j = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                        "-of", "json", str(path)]))
    return float(j["format"]["duration"]), any(s["codec_type"] == "audio" for s in j.get("streams", []))


def outro_fx(T):
    """From time T: blur and darken the last scene so the outro text stands out."""
    return (f"gblur=sigma=18:enable='gte(t,{T:.2f})',"
            f"eq=brightness=-0.18:saturation=0.85:enable='gte(t,{T:.2f})'")


def overlay_outro(inputs, fc, src_label, T, work):
    """Overlay the animated logo outro starting at time T. Returns the new video label."""
    pattern = outro.render(work.parent / "_outro_frames")
    inputs += ["-framerate", str(FPS), "-i", str(pattern)]
    k = sum(1 for x in inputs if x == "-i") - 1
    fc.append(f"[{k}:v]format=rgba,setpts=PTS-STARTPTS+{T:.3f}/TB[lg]")
    fc.append(f"{src_label}[lg]overlay=0:0:eof_action=pass:format=auto[ov]")
    return "[ov]"


def xf_dur(t):
    return XF.get(t, 0.45)


def chunks(text):
    words, out, cur = text.split(), [], []
    for w in words:
        cur.append(w)
        if len(cur) == 3 or w[-1] in ".,:;!?—":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def ts(s):
    s = max(0, s)
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02}:{s % 60:05.2f}"


def ass_escape(s):
    return s.replace("{", "(").replace("}", ")").replace("\\", "/")


def write_ass(path, shots, timing, quote, total):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter,94,&H00FFFFFF,&H00FFFFFF,&H00140E0A,&H96000000,-1,0,0,0,100,100,0,0,1,5,3,2,60,60,520,1
Style: Ref,Inter,48,&H0063C0F2,&H0063C0F2,&H00140E0A,&H96000000,-1,0,0,0,100,100,2,0,1,3,2,2,60,60,420,1
Style: Mark,Inter,34,&H50FFFFFF,&H50FFFFFF,&H80000000,&H00000000,-1,0,0,0,100,100,1,0,1,2,0,8,56,56,215,1
Style: OutName,Inter,84,&H00FFFFFF,&H00FFFFFF,&H00140E0A,&H96000000,-1,0,0,0,100,100,1,0,1,4,3,5,60,60,0,1
Style: OutHandle,Inter,50,&H0063C0F2,&H0063C0F2,&H00140E0A,&H96000000,-1,0,0,0,100,100,1,0,1,3,2,5,60,60,0,1
Style: OutBtn,Inter,46,&H00140E0A,&H00140E0A,&H0063C0F2,&H0063C0F2,-1,0,0,0,100,100,2,0,3,20,0,5,60,60,0,1
Style: OutSub,Inter,36,&H00E6F0F5,&H00E6F0F5,&H00140E0A,&H96000000,0,0,0,0,100,100,1,0,1,2,2,5,60,60,0,1
Style: OutTag,Inter,40,&H00F0FAFF,&H00F0FAFF,&H00140E0A,&H96000000,0,0,0,0,100,100,0,0,1,2,2,5,90,90,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    qn = re.sub(r"[^a-z ]", "", quote.get("text", "").lower())
    for i, (shot, tm) in enumerate(zip(shots, timing)):
        keys = {k.lower().strip(".,!?;:'\"") for kw in shot.get("keywords", []) for k in kw.split()}
        groups = chunks(shot["voiceover"])
        total_chars = sum(len(" ".join(g)) for g in groups) or 1
        t0 = tm["vo_start"]
        for gi, g in enumerate(groups):
            d = tm["vo_dur"] * len(" ".join(g)) / total_chars
            end = t0 + d if gi < len(groups) - 1 else tm["vo_start"] + tm["vo_dur"] + 0.35
            txt = " ".join((GOLD + ass_escape(w) + WHITE) if w.lower().strip(".,!?;:'\"") in keys
                           else ass_escape(w) for w in g)
            ev.append(f"Dialogue: 1,{ts(t0)},{ts(end)},Cap,,0,0,0,,"
                      r"{\fscx82\fscy82\t(0,110,\fscx100\fscy100)}" + txt)
            t0 += d
        vn = re.sub(r"[^a-z ]", "", shot["voiceover"].lower())
        if qn and qn[:40] in vn:
            ev.append(f"Dialogue: 0,{ts(tm['vo_start'])},{ts(tm['vo_start'] + tm['vo_dur'] + 0.4)},Ref,,0,0,0,,"
                      r"{\fad(300,200)}— " + ass_escape(quote.get("ref", "")) + " —")
    main_end = total - config.OUTRO_SECONDS
    ev.append(f"Dialogue: 0,{ts(0)},{ts(main_end)},Mark,,0,0,0,,{ass_escape(config.CHANNEL_HANDLE)}")
    o = main_end
    ev.append(f"Dialogue: 2,{ts(o + 1.0)},{ts(total)},OutHandle,,0,0,0,," r"{\pos(540,1200)\fad(350,0)}"
              + ass_escape(config.CHANNEL_HANDLE))
    ev.append(f"Dialogue: 2,{ts(o + 1.35)},{ts(total)},OutBtn,,0,0,0,,"
              r"{\pos(540,1375)\fad(250,0)\fscx70\fscy70\t(0,220,\fscx100\fscy100)}  " + ass_escape(config.OUTRO_CTA) + "  ")
    ev.append(f"Dialogue: 2,{ts(o + 1.15)},{ts(total)},OutSub,,0,0,0,," r"{\pos(540,1262)\fad(350,0)}"
              + ass_escape(config.OUTRO_PLATFORMS))
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def build(ep, clip_paths, work: Path):
    work.mkdir(parents=True, exist_ok=True)
    script = ep["script"]
    shots = script["shots"]
    n = len(shots)
    assert len(clip_paths) == n, f"need {n} clips, got {len(clip_paths)}"
    trans = [shots[i].get("transition_out", "fade") if i < n - 1 else "none" for i in range(n)]
    trans = [t if t == "none" or t in XF or t in (
        "smoothleft", "smoothright", "smoothup", "zoomin", "circleopen", "radial", "hblur",
        "slideleft", "slideup") else "fade" for t in trans]
    xfs = [xf_dur(t) if t != "none" else 0.0 for t in trans]

    # 1) narration per shot -> shot lengths
    timing, start = [], 0.0
    for i, s in enumerate(shots):
        vo = work / f"vo_{i}.wav"
        d = voice.narrate(s["voiceover"], vo)
        lead = (xfs[i - 1] * 0.6 + 0.15) if i > 0 else 0.35
        L = lead + d + 0.45 + (1.8 if i == n - 1 else 0)
        timing.append({"start": start, "len": L, "vo": str(vo), "vo_dur": d, "vo_start": start + lead})
        start += L
    total = start + config.OUTRO_SECONDS

    # 2) normalise each clip to 1080x1920@30 with exactly the needed length (+ overlap)
    for i, (clip, tm) in enumerate(zip(clip_paths, timing)):
        need = tm["len"] + xfs[i]
        c, has_audio = probe(clip)
        f = min(max(need / c, 1.0), 1.35)
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
              f"setpts={f:.4f}*PTS,tpad=stop_mode=clone:stop_duration={need:.2f},"
              f"trim=duration={need:.3f},setsar=1,format=yuv420p")
        run(["ffmpeg", "-y", "-i", str(clip), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "16", str(work / f"shot_{i}.mp4")])
        amb = work / f"amb_{i}.wav"
        if has_audio:
            af = (f"atempo={1 / f:.4f},apad,atrim=duration={need:.3f},"
                  f"afade=t=in:d=0.3,afade=t=out:st={max(0, need - 0.4):.2f}:d=0.4")
            run(["ffmpeg", "-y", "-i", str(clip), "-vn", "-af", af, "-ar", "44100", "-ac", "2", str(amb)])
        else:
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{need:.3f}", str(amb)])

    # 3) captions + music
    write_ass(work / "captions.ass", shots, timing, script.get("quote", {}), total)
    mus = music.pick_or_make(total + 1, work / "music.wav")

    # 4) one pass: transitions + grade + captions + audio mix
    inputs, fc = [], []
    for i in range(n):
        inputs += ["-i", str(work / f"shot_{i}.mp4")]
    last, offset = "[0:v]", 0.0
    for i in range(n - 1):
        offset += timing[i]["len"]
        out = f"[x{i}]"
        fc.append(f"{last}[{i + 1}:v]xfade=transition={trans[i]}:duration={xfs[i]:.2f}:offset={offset:.3f}{out}")
        last = out
    fontsdir = str((config.ASSETS / "fonts").resolve())
    T = total - config.OUTRO_SECONDS
    fc.append(f"{last}tpad=stop_mode=clone:stop_duration={config.OUTRO_SECONDS + 1:.2f},"
              f"eq=contrast=1.04:saturation=1.06,vignette=PI/6,noise=alls=3:allf=t,{outro_fx(T)}[pre]")
    a_labels = []
    for i, tm in enumerate(timing):
        inputs += ["-i", tm["vo"]]
        k = len(inputs) // 2 - 1
        ms = int(tm["vo_start"] * 1000)
        fc.append(f"[{k}:a]aresample=44100,pan=stereo|c0=c0|c1=c0,adelay={ms}|{ms}[vo{i}]")
        a_labels.append(f"[vo{i}]")
    for i, tm in enumerate(timing):
        inputs += ["-i", str(work / f"amb_{i}.wav")]
        k = len(inputs) // 2 - 1
        ms = int(tm["start"] * 1000)
        fc.append(f"[{k}:a]volume=0.22,adelay={ms}|{ms}[am{i}]")
        a_labels.append(f"[am{i}]")
    inputs += ["-stream_loop", "-1", "-i", str(mus)]
    k = n * 3
    fc.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.16,"
              f"atrim=duration={total:.3f},afade=t=out:st={max(0, total - 2.5):.2f}:d=2.5[mu]")
    a_labels.append("[mu]")
    ov = overlay_outro(inputs, fc, "[pre]", T, work)
    fc.append(f"{ov}subtitles=captions.ass:fontsdir='{fontsdir}',trim=duration={total:.3f},format=yuv420p[v]")
    fc.append(f"{''.join(a_labels)}amix=inputs={len(a_labels)}:normalize=0:duration=longest,"
              f"atrim=duration={total:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    out = work / "final.mp4"
    for vbit in ("2.8M", "2.0M", "1.5M"):
        run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-preset", "medium", "-b:v", vbit, "-maxrate", "3.4M", "-bufsize", "6M",
             "-profile:v", "high", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
             "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)], cwd=work)
        if out.stat().st_size / 1e6 <= MAX_MB:
            break
    return out, total


def build_full(ep, clip, work: Path):
    """One long Veo video that already tells the whole story: lay narration, captions and music over it."""
    work.mkdir(parents=True, exist_ok=True)
    script = ep["script"]
    shots = script["shots"]
    n = len(shots)
    V, has_audio = probe(clip)
    durs = []
    for i, s in enumerate(shots):
        durs.append(voice.narrate(s["voiceover"], work / f"vo_{i}.wav"))
    need = sum(durs) + 0.5 * n + 1.8          # narration + minimum breathing room + end card
    f = min(max(need / V, 1.0), 1.3)          # slow the video a little only if narration is longer
    total = max(V * f, need)
    total = min(total, 59.0 - config.OUTRO_SECONDS)
    T = total
    total += config.OUTRO_SECONDS
    # spread lines evenly across the video so they follow the story order
    gap = max(0.35, (T - 1.0 - sum(durs)) / n)
    timing, t = [], 0.6 if gap > 0.6 else 0.35
    for i, d in enumerate(shots):
        timing.append({"start": t - 0.3, "len": durs[i] + gap, "vo": str(work / f"vo_{i}.wav"),
                       "vo_dur": durs[i], "vo_start": t})
        t += durs[i] + gap
    write_ass(work / "captions.ass", shots, timing, script.get("quote", {}), total)
    mus = music.pick_or_make(total + 1, work / "music.wav")
    fontsdir = str((config.ASSETS / "fonts").resolve())
    inputs = ["-i", str(clip)]
    fc = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
          f"setpts={f:.4f}*PTS,tpad=stop_mode=clone:stop_duration=9,trim=duration={total:.3f},setsar=1,"
          f"eq=contrast=1.04:saturation=1.06,vignette=PI/6,noise=alls=3:allf=t,{outro_fx(T)}[pre]"]
    labels = []
    for i, tm in enumerate(timing):
        inputs += ["-i", tm["vo"]]
        ms = int(tm["vo_start"] * 1000)
        fc.append(f"[{i + 1}:a]aresample=44100,pan=stereo|c0=c0|c1=c0,adelay={ms}|{ms}[vo{i}]")
        labels.append(f"[vo{i}]")
    k = n + 1
    if has_audio:
        fc.append(f"[0:a]aresample=44100,aformat=channel_layouts=stereo,atempo={1 / f:.4f},volume=0.25,"
                  f"apad,atrim=duration={total:.3f}[amb]")
        labels.append("[amb]")
    inputs += ["-stream_loop", "-1", "-i", str(mus)]
    fc.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.14,"
              f"atrim=duration={total:.3f},afade=t=out:st={max(0, total - 2.5):.2f}:d=2.5[mu]")
    labels.append("[mu]")
    ov = overlay_outro(inputs, fc, "[pre]", T, work)
    fc.append(f"{ov}subtitles=captions.ass:fontsdir='{fontsdir}',format=yuv420p[v]")
    fc.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest,"
              f"atrim=duration={total:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    out = work / "final.mp4"
    for vbit in ("2.8M", "2.0M", "1.5M"):
        run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-preset", "medium", "-b:v", vbit, "-maxrate", "3.4M", "-bufsize", "6M",
             "-profile:v", "high", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
             "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)], cwd=work)
        if out.stat().st_size / 1e6 <= MAX_MB:
            break
    return out, total
