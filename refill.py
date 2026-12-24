"""Monday refill: keeps scripts.json stocked so the daily video never runs dry.

Builds new trades-only scripts from library.json (real service calls written out in full) in the
weekly rotation -- Missed call #N, disaster-then-the-phone-rings, Try to break it, Rate my
voicemail (compare), Spanish, Missed call #N, disaster -- with fresh businesses, callers,
addresses and times. Every script passes check_scripts.py (shape, caller voice, no physical
instructions from the agent, calendar text fits) and a real Kokoro pass proving the video runs
under 30 s before it is added. Law and autos stay held (owner 12/18/2026).

Usage: python refill.py            top the unreleased bank up to TARGET (adds at most 7 a run)
       python refill.py --count 7  add exactly 7
Released tags come from `gh release list` (or the RELEASED env var, comma-separated, for testing).
"""
import datetime, json, os, random, re, subprocess, sys
import check_scripts as chk
import tts

TARGET, PER_RUN, MAX_SECS = 21, 7, 30.0
ROTATION = ["mc", "disaster", "try", "vm", "es", "mc", "disaster"]

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def en2(n):
    return ONES[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])


def en_house(n):
    """House numbers the way people say them: 412 'four twelve', 1180 'eleven eighty', 702 'seven oh two'."""
    if n < 100:
        return en2(n)
    hi, lo = n // 100, n % 100
    head = en2(hi)
    if lo == 0:
        return f"{head} hundred"
    return f"{head} oh {ONES[lo]}" if lo < 10 else f"{head} {en2(lo)}"


ES1 = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete "
       "dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete "
       "veintiocho veintinueve").split()
ES10 = "_ _ _ treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
ES100 = "_ ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split()


def es_num(n):
    if n < 30:
        return ES1[n]
    if n < 100:
        return ES10[n // 10] + ("" if n % 10 == 0 else " y " + ES1[n % 10])
    if n < 1000:
        if n == 100:
            return "cien"
        return ES100[n // 100] + ("" if n % 100 == 0 else " " + es_num(n % 100))
    return "mil" + ("" if n % 1000 == 0 else " " + es_num(n % 1000))


ES_HOURS = "_ una dos tres cuatro cinco seis siete ocho nueve diez once doce".split()
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
ES_DAYS = dict(zip(WEEKDAYS, ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado"]))

STREETS = ("Cedar Linden Maple Oak Pine Birch Walnut Elm Aspen Willow Juniper Hawthorn Chestnut Magnolia Sycamore Poplar "
           "Laurel Alder Hickory Spruce Cherry Orchard Meadow Ridge Brook Lake River Harbor Summit Highland Prairie Mill "
           "Park Garden Sunset Valley Forest Hillside Bay Grove").split()
STYPES = [("Street", "St"), ("Avenue", "Ave"), ("Road", "Rd"), ("Lane", "Ln"), ("Drive", "Dr"), ("Court", "Ct"), ("Way", "Way")]
PREFIX = ("Anchor|Apex|Beacon|Birchwood|Brightway|Canyon|Cascade|Clearview|Crestline|Eagle|Foothill|Granite|Heritage|"
          "Highland|Hometown|Lakeside|Landmark|Lone Pine|Meridian|Northgate|Oakridge|Pinnacle|Redwood|Riverbend|Sterling|"
          "Stonebridge|Sunrise|Timberline|TrueNorth|Twin Oaks|Westwind|Bluebird|Ironside|Silverline|Fairway|Goldenrod|"
          "Harborview|Kingsley|Mapleton").split("|")
SUFFIX = {"Plumbing": ["Plumbing"], "HVAC": ["Heating & Air", "HVAC", "Comfort Air"], "Roofing": ["Roofing"],
          "Electrical": ["Electric"], "Locksmith": ["Lock & Key", "Locksmith"], "Garage Doors": ["Garage Doors", "Overhead Doors"],
          "Pest Control": ["Pest Control", "Pest"], "Tree Service": ["Tree Care", "Tree Service"],
          "Appliance Repair": ["Appliance Repair", "Appliance"], "Water Restoration": ["Restoration"], "Septic": ["Septic"],
          "Gutters": ["Gutters"], "Chimney": ["Chimney"], "Glass Repair": ["Glass"], "Irrigation": ["Irrigation"],
          "Fencing": ["Fence"], "Pool Service": ["Pool Service", "Pools"]}
FEMALE = "amy ashley beth brenda carol chloe claire dana denise diana donna emily emma erin grace hannah heather helen jenna jennifer jessica jill julie karen kate katie kelly kim laura lauren linda lisa lucy megan melissa michelle molly nancy natalie nicole olivia paula rachel rebecca sandra sarah stephanie susan tina tracy wendy".split()
MALE = "adam alex andrew ben brian chris dan daniel david eric frank greg jake james jason jeff john kevin mark matt michael mike nick paul ray rob ryan sam scott steve tom tony".split()
MALE_ES = "carlos javier jorge jose juan luis miguel pedro".split()
VM_HOOKS = [["Rate my voicemail.", "Now hear it answered."], ["Rate this voicemail.", "Then rate this call."],
            ["Your voicemail vs. this.", "You be the judge."], ["Voicemail gets one star.", "This call gets five."]]


def hm(h):
    """float hour -> ('8:30 AM', '8:30', 'eight thirty', hour12, minutes)"""
    hh, mm = int(h), int(round((h - int(h)) * 60))
    h12 = hh % 12 or 12
    ap = "AM" if hh < 12 else "PM"
    words = ONES[h12] + ("" if mm == 0 else f" oh {ONES[mm]}" if mm < 10 else " " + en2(mm))
    short = f"{h12}" if mm == 0 else f"{h12}:{mm:02d}"
    return f"{h12}:{mm:02d} {ap}", short, words, h12, mm


def es_time(h, when):
    _, _, _, h12, mm = hm(h)
    art = "la" if h12 == 1 else "las"
    t = f"{art} {ES_HOURS[h12]}" + (" y media" if mm == 30 else "")
    if when == "Today":
        return f"{t} de esta mañana"
    if when == "Tonight":
        return f"{t} de esta noche"
    if when == "Tomorrow":
        return f"mañana a {t}"
    return f"el {ES_DAYS[when]} a {t}"


def released():
    if "RELEASED" in os.environ:
        return set(filter(None, os.environ["RELEASED"].split(",")))
    out = subprocess.run(["gh", "release", "list", "--limit", "500", "--json", "tagName", "-q", ".[].tagName"],
                         capture_output=True, text=True, check=True).stdout
    return set(out.split())


class Maker:
    def __init__(self, bank, paused, lib, rng):
        self.bank, self.rng, self.lib = bank, rng, lib
        everything = bank + paused
        self.next_id = max(int(s["id"].split("_")[0]) for s in everything) + 1
        self.mc = max([int(m.group(1)) for s in everything for m in [re.match(r"Missed call #(\d+)", s["hook"][0])] if m] or [0])
        self.used = {}
        for s in bank:
            if s.get("src"):
                self.used[s["src"]] = self.used.get(s["src"], 0) + 1
        self.biz = {s["business"] for s in everything}
        recent = bank[-20:]
        self.recent_names = {s["caller_name"].lower() for s in recent}
        self.cal = 0
        self.tries = sum(1 for s in bank if s["hook"][0] == "Try to break it.")
        self.vms = sum(1 for s in bank if s["format"] == "compare")

    def pick(self, pool):
        r = self.rng
        pool = sorted(pool, key=lambda e: (self.used.get(e["key"], 0), r.random()))
        return pool

    def name(self, gender, es=False):
        pool = MALE_ES if es else (FEMALE if gender == "female" else MALE)
        fresh = [n for n in pool if n not in self.recent_names] or pool
        n = self.rng.choice(fresh)
        self.recent_names.add(n)
        return "José" if n == "jose" else n.capitalize()

    def business(self, trade):
        for _ in range(200):
            b = f"{self.rng.choice(PREFIX)} {self.rng.choice(SUFFIX[trade])}"
            if b not in self.biz and len(b) <= 24:
                self.biz.add(b)
                return b
        return f"{self.rng.choice(PREFIX)} {SUFFIX[trade][0]}"  # every name used once already: reuse one

    def address(self):
        r = self.rng
        n = r.choice([r.randint(2, 99), r.randint(100, 999), r.randint(100, 999), r.randint(1000, 1999)])
        st, (full, ab) = r.choice(STREETS), r.choice(STYPES)
        return f"{n} {st} {full}", f"{en_house(n)} {st} {full}", f"{es_num(n).capitalize()}, {st} {full}", f"{n} {st} {ab}"

    def when(self, e, kind):
        """-> clock, when-label, day, booking hour, night?"""
        r = self.rng
        win = r.choice([w for w in e["window"] if not (kind == "try" and w == "night")] or ["evening"])
        mins = r.choice(range(5, 60, 5))
        if kind == "try":  # caller names the day
            clock_h = r.choice([18, 19, 20, 21]) if win != "day" else r.choice([10, 11, 13, 14, 15])
            label = "After hours" if win != "day" else r.choice(["On a job", "Crew on a job"])
            return clock_h + mins / 60, label, r.choice(WEEKDAYS), r.choice([9, 10, 11, 13, 14]), False
        if e.get("asap") and win in ("night", "evening"):  # lockouts: a tech within the hour
            c = (r.choice([0, 1, 2, 3]) if win == "night" else r.choice([18, 19, 20, 21, 22])) + mins / 60
            b = int(c) + (1.5 if c - int(c) > 0.5 else 1)
            return c, "Overnight" if win == "night" else "After hours", "Today" if win == "night" else "Tonight", b, win == "night"
        if win == "night":  # urgent overnight calls: on site within about two hours
            c = r.choice([0, 1, 2, 3, 4]) + mins / 60
            return c, "Overnight", "Today", int(c) + (2 if c - int(c) > 0.5 else 1.5), True
        if win == "morning":
            c = r.choice([5.5, 6, 6.5, 7]) + (mins % 30) / 60
            return c, "Before opening", "Today", r.choice([8, 8.5, 9, 9.5, 10]), False
        if win == "day":
            c = r.choice([9, 10, 11, 13, 14, 15]) + mins / 60
            label = r.choice(["On a job", "Crew on a job"] + (["On a roof"] if e["trade"] in ("Roofing", "Gutters") else []))
            return c, label, r.choice(WEEKDAYS), r.choice([9, 10, 11, 13, 14]), False
        c = r.choice([17, 18, 19, 20, 21, 22]) + mins / 60
        if e.get("urgent") and c <= 21.5 and r.random() < 0.5:
            b = int(c) + (2 if c - int(c) > 0.5 else 1.5)
            return c, "After hours", "Tonight", min(b, 23.5), False
        return c, "After hours", "Tomorrow", r.choice([7, 7.5, 8, 8.5, 9, 10, 11]), False

    def build(self, kind, e, details=True):
        r = self.rng
        es = kind == "es"
        gender = "male" if es else r.choice(["female", "male"])
        n = self.name(gender, es)
        biz = self.business(e["trade"])
        biz_sp = biz.replace("&", "and")
        addr, addr_say, addr_es, place = self.address()
        clock_h, label, day, bh, night = self.when(e, kind)
        clock = hm(clock_h)[0]
        btime, bshort, bsay = hm(bh)[:3]
        crew, noun = e["crew"], e["crew"].split(" ", 1)[1]
        if day == "Today":
            ph, phs = "this morning", "this morning"
        elif day == "Tomorrow":
            ph, phs = "tomorrow morning", "tomorrow morning"
        elif day == "Tonight":
            ph, phs = "tonight", "tonight"
        else:
            ph = phs = None
        when_txt = f"for {bshort} {ph}" if ph else f"for {day} at {bshort}"
        when_say = f"for {bsay} {phs}" if ph else f"for {day} at {bsay}"
        tail = " They have your details." if details else ""
        A, C = "ai", "caller"
        h12, ap = hm(clock_h)[3], ("AM" if clock_h < 12 else "PM")
        hook_time = {(12, "AM"): "midnight", (12, "PM"): "noon"}.get((h12, ap), f"{h12} {ap}")
        intro = r.choice(["Hi, it's {}.", "This is {}.", "Hey, it's {}."]).format(n)
        if kind == "es":
            hook = [f"{e['short']} at {hook_time}.", "Caller speaks Spanish."]
            lines = [(A, f"{biz}. How can I help?", f"{biz_sp}. ¿En qué le puedo ayudar?"),
                     (C, f"I'm {n}. {e['problem']}", f"Soy {n}. {e['problem_es']}"),
                     (A, f"I'll help, {n}. What's your address?", f"Le ayudo, {n}. ¿Cuál es su dirección?"),
                     (C, f"{addr}.", f"{addr_es}."),
                     (A, f"{crew} is booked {when_txt}.", f"{e['crew_es']} quedó agendado para {es_time(bh, day)}.")]
        elif kind == "try":
            if self.tries % 2 == 0 or not e.get("price_q"):
                hook = ["Try to break it.", "Caller tests the AI."]
                lines = [(A, f"{biz_sp}. How can I help?"),
                         (C, "Am I talking to a robot?"),
                         (A, "I'm the AI receptionist here. I can book you right now."),
                         (C, f"Fine. {n}, {addr}. {e['short']}. Make it {day}.", f"Fine. {n}, {addr_say}. {e['short']}. Make it {day}."),
                         (A, f"Done, {n}. {day} at {bshort}. The {noun} has your notes.", f"Done, {n}. {day} at {bsay}. The {noun} has your notes.")]
            else:
                hook = ["Try to break it.", "Caller wants an exact price."]
                lines = [(A, f"{biz_sp}. How can I help?"),
                         (C, f"How much for {e['price_q']}? Exact number."),
                         (A, f"The {noun} quotes on site. I can book the visit now."),
                         (C, f"Okay. {n}, {addr}. {day}.", f"Okay. {n}, {addr_say}. {day}."),
                         (A, f"You're booked {day} at {bshort}, {n}. The quote comes on site.", f"You're booked {day} at {bsay}, {n}. The quote comes on site.")]
        else:
            if kind == "mc":
                hook = [f"Missed call #{self.mc + 1}:", f"{e['short']} at {hook_time}."]
            elif kind == "disaster":
                hook = [e["disaster"], "Then the phone rings."]
            else:
                hook = VM_HOOKS[self.vms % len(VM_HOOKS)]
            greet = f"{biz_sp}{', overnight line' if night else ''}. How can I help?"
            lines = [(A, greet), (C, f"{intro} {e['problem']}")]
            if e.get("safety") == "electric":
                lines += [(A, "Any smoke or burning smell? If so, call 911.", "Any smoke or burning smell? If so, call nine one one."),
                          (C, f"No, nothing like that. {addr}.", f"No, nothing like that. {addr_say}."),
                          (A, f"Good. {crew} is booked {when_txt}.", f"Good. {crew} is booked {when_say}.")]
            elif e.get("safety") == "lines":
                lines += [(A, f"We'll send a crew, {n}. Anyone hurt, or lines down?"),
                          (C, f"No, nobody's hurt. {addr}.", f"No, nobody's hurt. {addr_say}."),
                          (A, f"Good. {crew} is booked {when_txt}.", f"Good. {crew} is booked {when_say}.")]
            else:
                lines += [(A, f"{e['ack']}, {n}. What's the address?"),
                          (C, f"{addr}.", f"{addr_say}."),
                          (A, f"{crew} is booked {when_txt}.{tail}", f"{crew} is booked {when_say}.{tail}")]
        title = f"{e['title']} · {n}"
        if chk.event_px(f"{btime} · {title}") > chk.EVENT_MAX:
            title = e["title"]
        if crew == "A crew":
            result = f"Crew booked, {btime}"
        elif noun == "inspector":
            result = f"Inspection booked, {btime}"
        elif noun == "estimator":
            result = f"Estimate booked, {btime}"
        else:
            result = f"Booked for {btime}" if day in ("Today", "Tomorrow", "Tonight") else f"Booked {day}, {btime}"
        code = f"mc{self.mc + 1}" if kind == "mc" else kind
        s = {"id": f"{self.next_id}_{code}_{e['key']}", "format": {"vm": "compare", "es": "spanish"}.get(kind, "save"),
             "trade": e["trade"], "clock": clock, "when": label, "business": biz, "caller_name": n, "caller_gender": gender,
             "lang": "es" if es else "en", "hook": hook,
             "lines": [dict(zip(("who", "text", "say"), l)) if len(l) == 3 and l[2] != l[1] else {"who": l[0], "text": l[1]} for l in lines],
             "booking": {"cal": ["Google", "Outlook"][self.cal % 2], "day": day, "time": btime, "hour": bh, "title": title, "place": place},
             "lead": {"name": n, "need": e["need"] + (" (call in Spanish)" if es else ""), "booked": f"{day}, {btime}"},
             "result": result, "tags": [e["trade"]] + (["Spanish"] if es else []), "src": e["key"]}
        return s

    def eligible(self, kind):
        L = self.lib
        if kind == "disaster":
            return [e for e in L if e.get("disaster")]
        if kind == "es":
            return [e for e in L if e.get("problem_es") and not e.get("safety")]
        if kind == "try":
            want_price = self.tries % 2 == 1
            return [e for e in L if not e.get("safety") and not e.get("urgent") and (e.get("price_q") if want_price else True)]
        return list(L)

    def make(self, kind):
        for e in self.pick(self.eligible(kind))[:12]:
            for details in (True, False):
                s = self.build(kind, e, details)
                errs = chk.problems(s)
                try:
                    tts.check(s)
                except SystemExit:
                    errs.append("voice/gender")
                if errs:
                    print(f"  skip {s['id']}: {errs}", file=sys.stderr)
                    continue
                secs = chk.video_seconds(s)
                if secs > MAX_SECS:
                    print(f"  skip {s['id']}: {secs:.1f}s", file=sys.stderr)
                    continue
                self.next_id += 1
                self.used[e["key"]] = self.used.get(e["key"], 0) + 1
                self.cal += 1
                if kind == "mc":
                    self.mc += 1
                if kind == "try":
                    self.tries += 1
                if kind == "vm":
                    self.vms += 1
                print(f"+ {s['id']} ({secs:.1f}s)")
                return s
        raise RuntimeError(f"could not build a {kind} script")


def main():
    bank = json.load(open("scripts.json"))
    paused = json.load(open("paused_scripts.json")) if os.path.exists("paused_scripts.json") else []
    lib = json.load(open("library.json"))["entries"]
    done = released()
    left = sum(1 for s in bank if s["id"] not in done)
    if "--count" in sys.argv:
        want = int(sys.argv[sys.argv.index("--count") + 1])
    else:
        want = max(0, min(PER_RUN, TARGET - left))
    print(f"{left} scripts not yet made into videos; adding {want}")
    if not want:
        return
    iso = datetime.date.today().isocalendar()
    m = Maker(bank, paused, lib, random.Random(f"{iso[0]}-{iso[1]}-{len(bank)}"))
    start = sum(1 for s in bank if s.get("src")) % len(ROTATION)
    new = [m.make(ROTATION[(start + i) % len(ROTATION)]) for i in range(want)]
    json.dump(bank + new, open("scripts.json", "w"), indent=1, ensure_ascii=False)
    print(f"bank now {len(bank) + len(new)} scripts, {left + len(new)} waiting")


if __name__ == "__main__":
    main()
