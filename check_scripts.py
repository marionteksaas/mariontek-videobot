"""Check scripts before they enter the bank: shape, caller voice/gender, no physical instructions
from the agent, and real video length (voices each line with Kokoro, then applies render.js's
scene math -- the render fails above 30.5 s).

Usage: python check_scripts.py scripts.json [id ...]   (no ids = check every script)
Exit 0 = all pass; prints one line per script with its video length.
"""
import json, os, re, sys, tempfile, contextlib, io
import tts

MAX_LEN = 30.5
# Advance widths (px) of Inter 700 36px -- the calendar event line (#qT1 in stage.html), measured in Chromium.
# The line shows about 560 px before it is cut off with an ellipsis; EVENT_MAX leaves a margin for kerning.
INTER_700_36 = {"0": 24.3, "1": 15.5, "2": 22.7, "3": 23.2, "4": 24.3, "5": 22.4, "6": 23.4, "7": 21.6, "8": 23.4, "9": 23.4, " ": 8.5, "!": 12.2, "\"": 19.9, "#": 23.4, "$": 23.6, "%": 36.6, "&": 24.2, "'": 12.2, "(": 13.6, ")": 13.6, "*": 20.1, "+": 24.4, ",": 12.0, "-": 16.8, ".": 12.0, "/": 14.0, ":": 12.0, ";": 12.3, "<": 24.4, "=": 24.4, ">": 24.4, "?": 20.1, "@": 36.6, "A": 27.4, "B": 23.8, "C": 26.6, "D": 26.0, "E": 21.9, "F": 21.1, "G": 27.0, "H": 26.9, "I": 10.1, "J": 21.0, "K": 25.9, "L": 20.4, "M": 33.5, "N": 27.4, "O": 27.7, "P": 23.3, "Q": 28.0, "R": 23.6, "S": 23.6, "T": 24.0, "U": 26.4, "V": 27.4, "W": 38.1, "X": 26.6, "Y": 26.3, "Z": 23.9, "[": 13.6, "\\": 12.3, "]": 13.6, "^": 17.5, "_": 17.1, "`": 13.1, "a": 20.9, "b": 22.7, "c": 21.2, "d": 22.7, "e": 21.4, "f": 12.9, "g": 22.7, "h": 22.4, "i": 9.8, "j": 9.8, "k": 20.9, "l": 9.8, "m": 32.9, "n": 22.4, "o": 22.1, "p": 22.7, "q": 22.7, "r": 14.9, "s": 20.2, "t": 12.8, "u": 22.4, "v": 21.6, "w": 30.6, "x": 20.9, "y": 21.7, "z": 20.6, "{": 16.9, "|": 13.4, "}": 16.9, "~": 24.4, "·": 12.0, "’": 11.2, "é": 21.4, "á": 20.9, "í": 9.8, "ó": 22.1, "ñ": 22.4}
EVENT_MAX = 550


def event_px(text):
    return sum(INTER_700_36.get(c, 24.0) for c in text)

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
    if event_px(ev) > EVENT_MAX:
        out.append(f"calendar event text too wide ({event_px(ev):.0f} px > {EVENT_MAX}, gets cut off): {ev}")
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
