"""Pick the next script not yet released, write it to next.json, and write meta.json for posting."""
import json, subprocess, sys
done = set(subprocess.run(["gh", "release", "list", "--limit", "300", "--json", "tagName", "-q", ".[].tagName"],
                          capture_output=True, text=True).stdout.split())
scripts = json.load(open("scripts.json"))
nxt = next((s for s in scripts if s["id"] not in done), None)
if not nxt:
    print("Script bank empty — add scripts to scripts.json"); sys.exit(1)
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
print(nxt["id"])
