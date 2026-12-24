"""Check scripts before they enter the bank: shape, caller voice/gender, no physical instructions
from the agent, and real video length (voices each line with Kokoro, then applies render.js's
scene math -- the render fails above 30.5 s).

Usage: python check_scripts.py scripts.json [id ...]   (no ids = check every script)
Exit 0 = all pass; prints one line per script with its video length.
"""
import json, os, re, sys, tempfile, contextlib, io
import tts

MAX_LEN = 30.5
BANNED = re.compile(r"\b(shut (it|the)|turn (it|the) off|flip|reset|unplug|valve|breaker panel|touch the wire)", re.I)
NEED = ("id", "format", "trade", "clock", "when", "business", "caller_name", "caller_gender", "lang",
        "hook", "lines", "booking", "lead", "result", "tags")
FORMATS = {"save", "compare", "spanish"}  # law/autos are held (owner 12/18/2026): trades only


def problems(s):
    out = [f"missing {k}" for k in NEED if k not in s]
    if out:
        return out
    if s["format"] not in FORMATS:
        out.append(f'format "{s["format"]}" not allowed (trades only)')
    if len(s["hook"]) != 2 or not all(s["hook"]):
        out.append("hook must be two lines")
    if not 4 <= len(s["lines"]) <= 6 or s["lines"][0]["who"] != "ai" or s["lines"][-1]["who"] != "ai":
        out.append("lines: 4-6 turns, agent first and last")
    for l in s["lines"]:
        if l["who"] == "ai" and BANNED.search(l["text"]):
            out.append(f'agent gives a physical instruction: {l["text"]}')
        if re.search(r"\d", l.get("say", l["text"])) and s["lang"] == "en":
            out.append(f'digits in spoken text (add "say"): {l["text"]}')
    ev = f'{s["booking"]["time"]} · {s["booking"]["title"]}'
    if len(ev) > 32:
        out.append(f"calendar event text too long ({len(ev)} > 32 chars, gets cut off): {ev}")
    if "mariontek" in json.dumps(s["lines"]).lower():
        out.append("agent must answer in the business's name, not Mariontek's")
    return out


def video_seconds(s, k=None):
    """Exact length render.js will produce, from a real Kokoro pass."""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "s.json")
        json.dump(s, open(p, "w"), ensure_ascii=False)
        with contextlib.redirect_stdout(io.StringIO()):
            tts.main(p, d)
        tl = json.load(open(os.path.join(d, "timeline.json")))
    first = 3.0 if s["format"] == "compare" else 2.5
    last = tl["lines"][-1]
    call = 0.15 + last["start"]
    cal = max(3.4, (last["end"] - last["start"]) + 0.8)
    return first + call + cal + 3.6 + 4.0


def main(path, ids):
    bank = json.load(open(path))
    pick = [s for s in bank if not ids or s["id"] in ids]
    seen, bad = set(), 0
    for s in bank:
        if s["id"] in seen:
            print(f'{s["id"]}: DUPLICATE id'); bad += 1
        seen.add(s["id"])
    for s in pick:
        errs = problems(s)
        if not errs:
            try:
                tts.check(s)
            except SystemExit:
                errs.append("caller voice/gender check failed")
        secs = None
        if not errs:
            secs = video_seconds(s)
            if secs > MAX_LEN:
                errs.append(f"video {secs:.1f}s > {MAX_LEN}s -- shorten the lines")
        print(f'{s["id"]}: {"OK" if not errs else "FAIL"}' + (f" {secs:.1f}s" if secs else "") + ("".join(f"\n   - {e}" for e in errs)))
        bad += bool(errs)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1], set(sys.argv[2:]))
