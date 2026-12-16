"""Free text-to-speech for each call line (Kokoro-82M, Apache-2.0, runs locally).

Writes two stems the same length -- ai.wav (the Mariontek agent, kept clean) and caller.wav
(filtered to sound like a phone line in render.js) -- plus timeline.json with each line's timing
and its 2-4 word on-screen caption chunks.

Every script must declare caller_gender ("male" | "female"). The build fails if the caller's
first name is a known name of the other gender, or if a language has no voice for that gender.
"""
import json, os, re, sys
import numpy as np, soundfile as sf
from kokoro_onnx import Kokoro

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 24000
GAP = 0.2  # seconds between turns

VOICES = {
    "en": {"ai": ("af_heart", 1.08), "female": ("af_bella", 1.1), "male": ("am_michael", 1.1), "lang": "en-us"},
    "es": {"ai": ("ef_dora", 1.0), "male": ("em_alex", 1.02), "lang": "es"},
}
FEMALE = set("""amy ashley beth brenda carol chloe claire dana denise diana donna elena emily emma erin gina grace hannah
heather helen jenna jennifer jessica jill julie karen kate katie kelly kim laura lauren linda lisa lucy maria megan
melissa michelle molly nancy natalie nicole olivia patricia paula priya rachel rebecca rosa sandra sarah sofia sophia
stephanie susan tina tracy wendy ana carmen lucia""".split())
MALE = set("""adam alex andrew ben brian carlos chris dan daniel david eric frank greg jake james jason javier jeff john
jorge jose juan kevin luis mark matt michael mike miguel nick paul pedro ray rob ryan sam scott steve tom tony""".split())


def fail(msg):
    print("SCRIPT CHECK FAILED:", msg, file=sys.stderr)
    sys.exit(2)


def check(s):
    g = s.get("caller_gender")
    if g not in ("male", "female"):
        fail(f'{s.get("id")}: caller_gender must be "male" or "female"')
    first = (s.get("caller_name") or "").split()[0].lower() if s.get("caller_name") else ""
    if first in FEMALE and g != "female":
        fail(f'{s["id"]}: caller "{s["caller_name"]}" reads as female but caller_gender is {g}')
    if first in MALE and g != "male":
        fail(f'{s["id"]}: caller "{s["caller_name"]}" reads as male but caller_gender is {g}')
    lang = s.get("lang", "en")
    if lang not in VOICES or g not in VOICES[lang]:
        fail(f'{s["id"]}: no {g} caller voice for language "{lang}"')


def trim(a, thr=0.004, pad=0.03):
    """Drop the near-silent head and tail Kokoro leaves on every clip."""
    idx = np.where(np.abs(a) > thr)[0]
    if not len(idx):
        return a
    p = int(pad * SR)
    return a[max(0, idx[0] - p): idx[-1] + p]


def chunks(text):
    """Split a line into 2-4 word caption chunks, breaking at punctuation where it can."""
    words, out, cur = [], [], []
    for w in text.split():  # keep "8 AM" / "2 PM" together
        if words and re.fullmatch(r"(AM|PM|A\.M\.|P\.M\.)[.,?!]?", w):
            words[-1] += " " + w
        else:
            words.append(w)
    for w in words:
        cur.append(w)
        if re.search(r"[.,?!:;]$", w) and not (len(cur) == 1 and not out):
            if len(cur) == 1 and out and len(out[-1]) <= 4:
                out[-1] += cur  # fold a lone end word into the chunk before it
            else:
                out.append(cur)
            cur = []
        elif len(cur) >= 4:
            out.append(cur); cur = []
    if cur:
        if len(cur) == 1 and out and len(out[-1]) <= 4:
            out[-1] += cur
        else:
            out.append(cur)
    return [" ".join(c) for c in out]


def main(script_path, out_dir):
    s = json.load(open(script_path))
    check(s)
    V = VOICES[s.get("lang", "en")]
    k = Kokoro(os.path.join(HERE, "kokoro-v1.0.onnx"), os.path.join(HERE, "voices-v1.0.bin"))
    os.makedirs(out_dir, exist_ok=True)
    ai, caller, timeline, t = [], [], [], 0.0
    for i, line in enumerate(s["lines"]):
        voice, speed = V["ai"] if line["who"] == "ai" else V[s["caller_gender"]]
        audio, sr = k.create(line.get("say", line["text"]), voice=voice, speed=speed, lang=V["lang"])
        assert sr == SR
        audio = trim(audio.astype(np.float32))
        dur = len(audio) / SR
        silent = np.zeros_like(audio)
        gap = np.zeros(int(GAP * SR), dtype=np.float32)
        (ai if line["who"] == "ai" else caller).extend([audio, gap])
        (caller if line["who"] == "ai" else ai).extend([silent, gap])
        cs = chunks(line["text"])
        weights = [len(c) + 4 for c in cs]
        acc, parts = 0.0, []
        for c, w in zip(cs, weights):
            parts.append({"text": c, "start": round(t + dur * acc / sum(weights), 3)})
            acc += w
        timeline.append({"i": i, "who": line["who"], "text": line["text"], "start": round(t, 3),
                         "end": round(t + dur, 3), "chunks": parts})
        t += dur + GAP
    sf.write(os.path.join(out_dir, "ai.wav"), np.concatenate(ai), SR)
    sf.write(os.path.join(out_dir, "caller.wav"), np.concatenate(caller), SR)
    json.dump({"duration": round(t - GAP, 3), "lines": timeline}, open(os.path.join(out_dir, "timeline.json"), "w"), indent=1)
    print(f"call audio {t - GAP:.2f}s, {len(timeline)} lines")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
