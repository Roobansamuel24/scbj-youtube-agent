"""Manual test: can this Gemini key use Veo? Tries shot 1 of the current episode."""
from . import config, state, veo, telegram as tg

ms = veo.models()
print("Veo / video models visible to this key:", ms or "none")
ep = state.load_ep(state.load().get("current"))
prompt = ep["script"]["shots"][0]["veo_prompt"] if ep else "A cute 3D animated lamb in a snowy meadow at sunrise, Pixar style, vertical 9:16"
results = []
for m in ms[:3]:
    ok, msg = veo.generate(prompt, "/tmp/veo_test.mp4", m)
    print(m, "->", ok, msg)
    results.append(f"{m}: {'OK' if ok else msg[:200]}")
    if ok:
        tg.send_video("/tmp/veo_test.mp4", caption=f"🎉 Veo API works with your key ({tg.esc(m)}). This is Shot 1.")
        break
else:
    tg.send("🔎 Veo API test with your Gemini key:\n" + tg.esc("\n".join(results) or "No Veo models are available to this key."))
