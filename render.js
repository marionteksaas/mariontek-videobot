// Renders one Mariontek short (v2, live-call format), 1080x1920 @30 fps, 24-30 s:
//   hook (incoming call, 2.5 s) or compare (voicemail vs Mariontek, 3 s)
//   -> live call with 2-4 word captions -> calendar snap-in (the last line plays over it)
//   -> owner's inbox + "Receptionist work. No salary." -> mandatory end card (logo, MARIONTEK,
//   mariontek.com, Try it free for 7 days).
// Audio: one phone ring at 0:00, the agent clean, the caller band-limited like a phone line,
// stereo 48 kHz AAC, loudness-normalized to -14 LUFS. Video: H.264 High 4.1, yuv420p, constant 30 fps.
// Usage: node render.js <script.json> <outDir> [--stills]
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), path = require('path');

const FPS = 30, W = 1080, H = 1920, MAX_LEN = 30.5;
const [, , scriptPath, outDir, flag] = process.argv;
const S = JSON.parse(fs.readFileSync(scriptPath, 'utf8'));
const TL = JSON.parse(fs.readFileSync(path.join(outDir, 'timeline.json'), 'utf8'));

const first = S.format === 'compare' ? ['compare', 3.0] : ['hook', 2.5];
const LEAD = 0.15;                                   // call audio starts this long into the call scene
const last = TL.lines[TL.lines.length - 1];
const callT = LEAD + last.start;                     // the call scene runs until the last line begins
const calT = Math.max(3.4, (last.end - last.start) + 0.8);
const SCENES = [first, ['call', callT], ['cal', calT], ['owner', 3.6], ['end', 4.0]];
const total = SCENES.reduce((a, s) => a + s[1], 0);
if (total > MAX_LEN) { console.error(`Video would run ${total.toFixed(1)}s (max ${MAX_LEN}). Shorten the script.`); process.exit(3); }

const audioAt = first[1] + LEAD;                     // video time when the call audio starts
const PER = {
  legal: { tagline: 'AI intake for law firms', close: ['Intake work.', 'No added headcount.'] },
  autos: { tagline: 'The AI receptionist for dealers' },
  spanish: { tagline: 'Answers in English and Spanish' },
};
const DATA = { ...S, tl: TL, tagline: 'The AI receptionist for the trades', ...(PER[S.format] || {}) };

function ff(args) { execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', ...args], { stdio: 'inherit' }); }

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.addInitScript(d => { window.DATA = d; }, DATA);
  await page.goto('file://' + path.join(__dirname, 'stage.html'));
  await page.evaluate(() => document.fonts.ready);

  let off = 0; const starts = {};
  for (const [sc, T] of SCENES) { starts[sc] = off; off += T; }
  const at = (sc, t) => [sc, t, SCENES.find(s => s[0] === sc)[1], starts[sc] + t - audioAt];

  if (flag === '--stills') {
    const picks = [[first[0], 0], [first[0], 2.0], ['call', 1.2], ['call', callT * 0.6], ['cal', 1.4], ['owner', 2.4], ['end', 3.0]];
    for (const [sc, t] of picks) {
      await page.evaluate(a => window.frame(...a), at(sc, t));
      await page.screenshot({ path: path.join(outDir, `still_${sc}_${t.toFixed(1)}.jpg`), type: 'jpeg', quality: 85 });
    }
    await browser.close(); return;
  }

  // Cover image = frame 0 (brand mark + hook, nothing fading in). Instagram is given it as the reel cover.
  await page.evaluate(a => window.frame(...a), at(first[0], 0));
  await page.screenshot({ path: path.join(outDir, 'cover.jpg'), type: 'jpeg', quality: 90 });

  const parts = [];
  for (const [sc, T] of SCENES) {
    const n = Math.round(T * FPS), tmp = path.join(outDir, `scene_${sc}.tmp.mp4`), fin = path.join(outDir, `scene_${sc}.mp4`);
    const enc = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
      '-c:v', 'libx264', '-profile:v', 'high', '-level', '4.1', '-crf', '18', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', String(FPS), tmp]);
    const done = new Promise((res, rej) => enc.on('close', c => c === 0 ? res() : rej(new Error('ffmpeg ' + c))));
    for (let i = 0; i < n; i++) {
      await page.evaluate(a => window.frame(...a), at(sc, i / FPS));
      const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
      if (!enc.stdin.write(buf)) await new Promise(r => enc.stdin.once('drain', r));
    }
    enc.stdin.end(); await done; fs.renameSync(tmp, fin); parts.push(fin);
    console.log(`${sc}: ${n} frames`);
  }
  await browser.close();

  const list = path.join(outDir, 'list.txt'), silent = path.join(outDir, 'video_silent.mp4');
  fs.writeFileSync(list, parts.map(p => `file '${path.resolve(p)}'`).join('\n'));
  ff(['-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', silent]);

  // Sound: one ring at 0:00, the call (agent clean, caller as a phone line), a chime when the
  // booking snaps in, a soft tone under the end card. Then -14 LUFS, stereo, 48 kHz.
  const ms = x => Math.round(x * 1000);
  const snapAt = starts.cal + 0.75, endAt = starts.end + 0.05;
  const mix = path.join(outDir, 'mix.wav');
  ff(['-i', path.join(outDir, 'ai.wav'), '-i', path.join(outDir, 'caller.wav'),
    '-f', 'lavfi', '-i', `aevalsrc='0.08*(sin(2*PI*440*t)+sin(2*PI*480*t))*min(1\\,t*40)*min(1\\,(0.7-t)*25)':s=48000:d=0.7`,
    '-f', 'lavfi', '-i', `aevalsrc='0.2*sin(2*PI*880*t)*exp(-5*t)+0.16*sin(2*PI*1318.5*t)*exp(-5*(t-0.1))*gte(t\\,0.1)':s=48000:d=1.0`,
    '-f', 'lavfi', '-i', `aevalsrc='0.1*(sin(2*PI*523.25*t)+sin(2*PI*659.25*t)+sin(2*PI*783.99*t))*exp(-1.4*t)':s=48000:d=3`,
    '-filter_complex',
    `[0:a]aresample=48000,adelay=${ms(audioAt)}|${ms(audioAt)},volume=1.5[ai];` +
    `[1:a]aresample=48000,highpass=f=300,lowpass=f=3400,acompressor=threshold=0.08:ratio=4:attack=5:release=80,volume=2.2,adelay=${ms(audioAt)}|${ms(audioAt)}[cl];` +
    `[3:a]adelay=${ms(snapAt)}|${ms(snapAt)}[k];` +
    `[4:a]adelay=${ms(endAt)}|${ms(endAt)}[e];` +
    `[2:a][ai][cl][k][e]amix=inputs=5:normalize=0,apad,atrim=0:${total.toFixed(3)},aformat=channel_layouts=stereo[a]`,
    '-map', '[a]', '-ar', '48000', mix]);
  // Two-pass loudness normalization to -14 LUFS integrated, -1.5 dBTP.
  const probe = require('child_process').spawnSync('ffmpeg', ['-hide_banner', '-nostats', '-i', mix, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'], { encoding: 'utf8' });
  const m = JSON.parse(probe.stderr.slice(probe.stderr.lastIndexOf('{'), probe.stderr.lastIndexOf('}') + 1));
  const ln = `loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=${m.input_i}:measured_TP=${m.input_tp}:measured_LRA=${m.input_lra}:measured_thresh=${m.input_thresh}:offset=${m.target_offset}:linear=true`;
  ff(['-i', silent, '-i', mix, '-filter_complex', `[1:a]${ln},aresample=48000[a]`,
    '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-ar', '48000', '-ac', '2',
    '-t', total.toFixed(3), '-movflags', '+faststart', path.join(outDir, `${S.id}.mp4`)]);
  console.log('done', `${S.id}.mp4`, total.toFixed(2) + 's');
})().catch(e => { console.error(e); process.exit(1); });
