"""Demo: build today's Short fully automatically from free stills (does not change the episode)."""
import json
import shutil
from pathlib import Path
from . import config, state, editor, stills, telegram as tg

def main():
    ep = state.load_ep(state.load()["current"])
    work = config.WORK / ("demo-" + ep["id"])
    clips, used = stills.make_clips(ep, work)
    out, dur = editor.build(ep, clips, work)
    out_dir = Path("demo-out"); out_dir.mkdir(exist_ok=True)
    shutil.copy(out, out_dir / "demo.mp4")
    for p in work.glob("still_*.png"):
        shutil.copy(p, out_dir / p.name)
    (out_dir / "sources.json").write_text(json.dumps(used))
    print("image sources:", used, "| duration", round(dur, 1))
    tg.send_video(out, caption=f"🧪 <b>DEMO: free automatic version</b> (no Gemini video)\n"
                               f"{tg.esc(ep['script']['title'])} · {dur:.0f}s\n"
                               f"Images: {tg.esc(', '.join(sorted(set(used))))}. This is only a demo and isn't queued for posting.")

if __name__ == "__main__":
    main()
