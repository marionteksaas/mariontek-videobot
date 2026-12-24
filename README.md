# Mariontek video bot

Once a day this repository renders one short demo-call video and publishes it as a release.
Mariontek's posting service picks up each new release, oldest first, and posts it to YouTube Shorts, Facebook and Instagram (TikTok is posted by hand).

- `scripts.json` — the call scripts (one per video), made in order. Trades only; law and autos are held in `paused_scripts.json`.
- `refill.py` + `library.json` — every Monday the **Refill script bank** action tops the bank up to 21 waiting scripts (7 a week), built from the scenario library in the weekly rotation: Missed call #N, disaster then the phone rings, Try to break it, Rate my voicemail, Spanish. Add scenarios to `library.json` to widen the variety.
- `check_scripts.py` — checks scripts before they go in: shape, caller voice, no hands-on instructions from the agent, calendar text fits, and the real video length (under 30 s).
- `batch_2026_12.py` — the 21 hand-written scripts added 12/24/2026.
- If 7 or fewer scripts are left, the video action opens a "Video script bank low" issue; an empty bank stops the run quietly instead of failing.
- `tts.py` — voices (Kokoro, open source, runs on the runner).
- `stage.html` + `render.js` — the animation, ending on the Mariontek end card (logo, name, mariontek.com).
- Everything here is free: GitHub Actions on a public repo, open-source voice model, Chromium and ffmpeg.

---
Copyright (c) 2026 MARIONTEK LLC. All rights reserved. See LICENSE.
