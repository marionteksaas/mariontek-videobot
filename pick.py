"""Pick the next script not yet released, write it to next.json, and write meta.json for posting."""
import json, subprocess, sys
done = set(subprocess.run(["gh", "release", "list", "--limit", "200", "--json", "tagName", "-q", ".[].tagName"],
                          capture_output=True, text=True).stdout.split())
scripts = json.load(open("scripts.json"))
nxt = next((s for s in scripts if s["id"] not in done), None)
if not nxt:
    print("Script bank empty — add scripts to scripts.json"); sys.exit(1)
json.dump(nxt, open("next.json", "w"))
tag = "".join(c for c in nxt["trade"] if c.isalpha())
caption = (f'{nxt["clock"]}. {" ".join(nxt["hook"])} Mariontek answered in the business\'s name and {nxt["result"][0].rstrip(".").lower()}.\n\n'
           "Demo call. Mariontek — the AI receptionist for the trades. Try it free for 7 days at mariontek.com\n\n"
           f"#{tag} #smallbusiness #contractor #aireceptionist #mariontek")
meta = {"id": nxt["id"], "title": f'{nxt["hook"][0]} {nxt["hook"][1]} | Mariontek AI receptionist (demo) #shorts',
        "caption": caption, "tags": [nxt["trade"], "AI receptionist", "small business", "Mariontek"]}
json.dump(meta, open("meta.json", "w"), indent=1)
print(nxt["id"])
