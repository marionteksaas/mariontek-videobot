# Mariontek video bot

Twice a day this repository renders one short demo-call video and publishes it as a release.
Mariontek's posting service picks up each new release and posts it to YouTube Shorts and TikTok.

- `scripts.json` — the call scripts (one per video). Add more to keep the queue full.
- `tts.py` — voices (Kokoro, open source, runs on the runner).
- `stage.html` + `render.js` — the animation, ending on the Mariontek end card (logo, name, mariontek.com).
- Everything here is free: GitHub Actions on a public repo, open-source voice model, Chromium and ffmpeg.

---
Copyright (c) 2026 MARIONTEK LLC. All rights reserved. See LICENSE.
