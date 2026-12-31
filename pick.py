"""Pick the next script not yet released, write it to next.json, and write meta.json for posting.

Outputs (GitHub step outputs): id = the script to render ("" when the bank is empty -- the run then
stops quietly instead of failing), left = scripts still waiting after this one.

Order (owner 12/30/2026):
  1. scripts marked "priority" (remakes of the best performers) go before the rest, in bank order;
  2. formats rotate: the pick skips any script whose series (missed call, disaster, try-to-break-it,
     voicemail, Spanish, same-call, or a plain call) matches either of the last two videos, then the last one,
     before falling back to the next in line.
Titles open on the emergency itself ("Locked out. Keys on the counter."), with no product label. The caption
still says it is a staged demo call, and the video and caption both end on a question.
"""
import json, os, re, subprocess, sys

# check=True: if the release list can't be read, stop -- never re-render a video that already exists.
rels = json.loads(subprocess.run(["gh", "release", "list", "--limit", "500", "--json", "tagName,publishedAt"],
                                 capture_output=True, text=True, check=True).stdout or "[]")
done = {r["tagName"] for r in rels}
recent = [r["tagName"] for r in sorted(rels, key=lambda r: r.get("publishedAt") or "", reverse=True)]
scripts = json.load(open("scripts.json"))
by_id = {s["id"]: s for s in scripts}


def series(s):
    i = s["id"]
    if s.get("format") == "spanish" or re.search(r"(^|_)es(_|$)", i):
        return "spanish"
    if s.get("format") == "compare" or "same_call" in i:
        return "same_call"
    for key, name in (("mc", "missed_call"), ("disaster", "disaster"), ("try", "try_break"),
                      ("voicemail", "voicemail"), ("vm", "voicemail")):
        if re.search(rf"(^|_){key}\d*(_|$)", i):
            return name
    return "call"


waiting = [s for s in scripts if s["id"] not in done]
waiting.sort(key=lambda s: -int(s.get("priority", 0)))  # stable: bank order kept within each group


def emit(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write("".join(f"{k}={v}\n" for k, v in kv.items()))


FORCE = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--id" else None  # rerender.yml: rebuild one released video
if FORCE:
    waiting = [by_id[FORCE]]

if not waiting:
    print("Script bank empty -- no video this run. The Monday refill adds more (Actions > Refill script bank).")
    emit(id="", left=0)
    sys.exit(0)

last = [series(by_id[t]) if t in by_id else None for t in recent[:2]]
nxt = waiting[0] if FORCE else (next((s for s in waiting if series(s) not in last), None)
       or next((s for s in waiting if series(s) != last[0]), None)
       or waiting[0])

fmt = nxt.get("format", "save")
ASK = {"compare": "Which ending is your business?", "spanish": "Could your phone answer in Spanish?"}
nxt["ask"] = nxt.get("ask") or ASK.get(fmt, "Would your phone have picked up?")
json.dump(nxt, open("next.json", "w"), ensure_ascii=False)

tags = " ".join("#" + "".join(ch for ch in t if ch.isalnum()) for t in nxt.get("tags", [nxt["trade"]]))
hook = " ".join(nxt["hook"])
what = hook if fmt == "compare" else f'{nxt["clock"]}, {nxt["when"].lower()}. {hook}'
if fmt == "legal":
    body = ("Answers live in your firm's name, discloses AI and recording, gives no legal advice, books the consultation "
            "and sends the intake and transcript to your inbox. Intake work without adding headcount.")
    tags += " #aireceptionist #mariontek"
else:
    lang = " Answers in English or Spanish." if fmt == "spanish" else ""
    body = ("Mariontek answers live in your business's name, books onto Google or Outlook, sends the transcript to your inbox."
            f"{lang} Receptionist work without a salary.")
    tags += " #smallbusiness #aireceptionist #mariontek"
caption = f'{what}\n{nxt["result"]}. (Staged demo call.)\n\n{body} 7-day free trial at mariontek.com\n\n{nxt["ask"]}\n\n{tags}'
meta = {"id": nxt["id"], "title": f"{hook} #shorts"[:100], "caption": caption,
        "tags": nxt.get("tags", []) + ["AI receptionist", "small business", "Mariontek"],
        "priority": bool(nxt.get("priority"))}
json.dump(meta, open("meta.json", "w"), indent=1, ensure_ascii=False)
emit(id=nxt["id"], left=len(waiting) - 1)
print(nxt["id"], f"[{series(nxt)}; last two: {last}]", f"({len(waiting) - 1} more waiting)")
