"""Pick the next script not yet released, write it to next.json, and write meta.json for posting.

Outputs (GitHub step outputs): id = the script to render ("" when the bank is empty -- the run then
stops quietly instead of failing), left = scripts still waiting after this one.
"""
import json, os, subprocess, sys

# check=True: if the release list can't be read, stop -- never re-render a video that already exists.
done = set(subprocess.run(["gh", "release", "list", "--limit", "500", "--json", "tagName", "-q", ".[].tagName"],
                          capture_output=True, text=True, check=True).stdout.split())
scripts = json.load(open("scripts.json"))
waiting = [s for s in scripts if s["id"] not in done]


def emit(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write("".join(f"{k}={v}\n" for k, v in kv.items()))


if not waiting:
    print("Script bank empty -- no video this run. The Monday refill adds more (Actions > Refill script bank).")
    emit(id="", left=0)
    sys.exit(0)
nxt = waiting[0]
json.dump(nxt, open("next.json", "w"), ensure_ascii=False)

fmt = nxt.get("format", "save")
tags = " ".join("#" + "".join(ch for ch in t if ch.isalnum()) for t in nxt.get("tags", [nxt["trade"]]))
what = " ".join(nxt["hook"]) if fmt == "compare" else f'{nxt["clock"]}, {nxt["when"].lower()}. {" ".join(nxt["hook"])}'
if fmt == "legal":
    body = ("Answers live in your firm's name, discloses AI and recording, gives no legal advice, books the consultation "
            "and sends the intake and transcript to your inbox. Intake work without adding headcount.")
    tags += " #aireceptionist #mariontek"
else:
    lang = " Answers in English or Spanish." if fmt == "spanish" else ""
    body = ("Answers live in your business's name, books onto Google or Outlook, sends the transcript to your inbox."
            f"{lang} Receptionist work without a salary.")
    tags += " #smallbusiness #aireceptionist #mariontek"
caption = f'{what}\n{nxt["result"]}. Demo call.\n\n{body} 7-day free trial at mariontek.com\n\n{tags}'
meta = {"id": nxt["id"], "title": f'{" ".join(nxt["hook"])} | Mariontek AI receptionist (demo) #shorts'[:100],
        "caption": caption, "tags": nxt.get("tags", []) + ["AI receptionist", "small business", "Mariontek"]}
json.dump(meta, open("meta.json", "w"), indent=1, ensure_ascii=False)
emit(id=nxt["id"], left=len(waiting) - 1)
print(nxt["id"], f"({len(waiting) - 1} more waiting)")
