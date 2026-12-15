"""Free text-to-speech for each call line (Kokoro-82M, Apache-2.0, runs locally)."""
import json, sys, os
import numpy as np, soundfile as sf
from kokoro_onnx import Kokoro

HERE = os.path.dirname(os.path.abspath(__file__))
VOICES = {"ai": ("af_heart", 1.05), "caller": ("am_michael", 1.1)}
# The caller's voice must match the name the caller gives. A script can set "caller_voice";
# otherwise a caller line that opens with a woman's first name switches the caller to a female voice.
FEMALE_CALLER = ("af_bella", 1.1)
FEMALE_NAMES = {
    "amy", "jenna", "rachel", "sarah", "emily", "jessica", "ashley", "megan", "laura", "lisa", "karen", "linda",
    "maria", "anna", "kate", "katie", "nicole", "julie", "susan", "donna", "carol", "nancy", "betty", "helen",
    "sandra", "michelle", "angela", "melissa", "stephanie", "rebecca", "kim", "kelly", "amanda", "heather",
    "christina", "lauren", "hannah", "olivia", "emma", "sophia", "grace", "chloe", "natalie", "diana", "tina",
    "erin", "beth", "jen", "jennifer", "liz", "elizabeth", "mary", "patricia", "barbara", "dana", "rosa", "ana",
    "priya", "mei", "lucy", "claire", "molly", "jill", "brenda", "denise", "tracy", "wendy", "paula", "gina",
}
GAP = 0.35  # seconds of silence between turns
SR = 24000


def main(script_path, out_dir):
    s = json.load(open(script_path))
    k = Kokoro(os.path.join(HERE, "kokoro-v1.0.onnx"), os.path.join(HERE, "voices-v1.0.bin"))
    os.makedirs(out_dir, exist_ok=True)
    chunks, timeline, t = [], [], 0.0
    caller = VOICES["caller"]
    if s.get("caller_voice"):
        caller = (s["caller_voice"], 1.1)
    elif any(l["text"].split()[0].lower().strip(".,!?'") in FEMALE_NAMES
             for l in s["lines"] if l["who"] == "caller" and l["text"].split()):
        caller = FEMALE_CALLER
    for i, line in enumerate(s["lines"]):
        voice, speed = VOICES["ai"] if line["who"] == "ai" else caller
        audio, sr = k.create(line.get("say", line["text"]), voice=voice, speed=speed, lang="en-us")
        assert sr == SR
        dur = len(audio) / sr
        timeline.append({"i": i, "who": line["who"], "text": line["text"], "start": round(t, 3), "end": round(t + dur, 3)})
        chunks.append(audio.astype(np.float32))
        chunks.append(np.zeros(int(GAP * sr), dtype=np.float32))
        t += dur + GAP
    sf.write(os.path.join(out_dir, "call.wav"), np.concatenate(chunks), SR)
    json.dump({"duration": round(t, 3), "lines": timeline}, open(os.path.join(out_dir, "timeline.json"), "w"), indent=1)
    print(f"call audio {t:.2f}s, {len(timeline)} lines")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
