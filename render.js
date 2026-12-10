// Renders one Mariontek short: hook -> call -> result -> end card (mandatory), 1080x1920 @30fps.
// Usage: node render.js <script.json> <outDir> [--stills]
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('child_process');
const fs = require('fs'), path = require('path');

const FPS = 30, W = 1080, H = 1920;
const [, , scriptPath, outDir, flag] = process.argv;
const S = JSON.parse(fs.readFileSync(scriptPath, 'utf8'));
const TL = JSON.parse(fs.readFileSync(path.join(outDir, 'timeline.json'), 'utf8'));
const LEAD = 0.5, TAIL = 0.8;
const SCENES = [
  ['hook', 3.0],
  ['call', LEAD + TL.duration + TAIL],
  ['result', 2.6],
  ['owner', 5.2],
  ['end', 3.6],
];
const DATA = { ...S, tl: TL, leadIn: LEAD, tagline: 'The AI receptionist for the trades', trial: 'Try it free for 7 days' };

function ff(args) { execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', ...args], { stdio: 'inherit' }); }

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.addInitScript(d => { window.DATA = d; }, DATA);
  await page.goto('file://' + path.join(__dirname, 'stage.html'));
  await page.evaluate(() => document.fonts.ready);

  if (flag === '--stills') {
    const picks = [['hook', 2.4], ['call', LEAD + TL.lines[2].start + 1.5], ['call', LEAD + TL.duration - 0.2], ['result', 2.0], ['owner', 3.0], ['end', 3.0]];
    for (const [sc, t] of picks) {
      const T = SCENES.find(s => s[0] === sc)[1];
      await page.evaluate(([a, b, c]) => window.frame(a, b, c), [sc, t, T]);
      await page.screenshot({ path: path.join(outDir, `still_${sc}_${t.toFixed(1)}.jpg`), type: 'jpeg', quality: 85 });
    }
    await browser.close(); return;
  }

  const parts = [];
  for (const [sc, T] of (process.env.AUDIO_ONLY ? [] : SCENES)) {
    const n = Math.round(T * FPS), tmp = path.join(outDir, `scene_${sc}.tmp.mp4`), fin = path.join(outDir, `scene_${sc}.mp4`);
    const enc = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
      '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', String(FPS), tmp]);
    const done = new Promise((res, rej) => enc.on('close', c => c === 0 ? res() : rej(new Error('ffmpeg ' + c))));
    for (let i = 0; i < n; i++) {
      await page.evaluate(([a, b, c]) => window.frame(a, b, c), [sc, i / FPS, T]);
      const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
      if (!enc.stdin.write(buf)) await new Promise(r => enc.stdin.once('drain', r));
    }
    enc.stdin.end(); await done; fs.renameSync(tmp, fin); parts.push(fin);
    console.log(`${sc}: ${n} frames`);
  }
  await browser.close();

  // Join scenes (same encoder settings) without re-encoding.
  const list = path.join(outDir, 'list.txt');
  const silent = path.join(outDir, 'video_silent.mp4');
  if (!process.env.AUDIO_ONLY) {
    fs.writeFileSync(list, parts.map(p => `file '${path.resolve(p)}'`).join('\n'));
    ff(['-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', silent]);
  }

  // Sound: phone ring under the hook, the call audio, a chime on the booking, a soft tone on the end card.
  const [hook, callT, res, own] = SCENES.map(s => s[1]);
  const total = SCENES.reduce((a, s) => a + s[1], 0);
  const callAt = hook + LEAD, chimeAt = hook + callT + 0.2, endAt = hook + callT + res + own + 0.1, ownAt = hook + callT + res + 0.25;
  const ms = x => Math.round(x * 1000);
  ff(['-i', silent, '-i', path.join(outDir, 'call.wav'),
    '-f', 'lavfi', '-i', `aevalsrc='0.18*(sin(2*PI*440*t)+sin(2*PI*480*t))*lt(mod(t\\,1.2)\\,0.8)':s=48000:d=${hook - 0.2}`,
    '-f', 'lavfi', '-i', `aevalsrc='0.22*sin(2*PI*880*t)*exp(-4*t)+0.18*sin(2*PI*1318.5*t)*exp(-4*(t-0.12))*gte(t\\,0.12)':s=48000:d=1.2`,
    '-f', 'lavfi', '-i', `aevalsrc='0.12*(sin(2*PI*523.25*t)+sin(2*PI*659.25*t)+sin(2*PI*783.99*t))*exp(-1.6*t)':s=48000:d=2.5`,
    '-f', 'lavfi', '-i', `aevalsrc='0.2*sin(2*PI*1046.5*t)*exp(-7*t)+0.16*sin(2*PI*1568*t)*exp(-7*(t-0.09))*gte(t\\,0.09)':s=48000:d=0.8`,
    '-f', 'lavfi', '-i', `aevalsrc='0.035*(sin(2*PI*220*t)+sin(2*PI*277.18*t)+sin(2*PI*329.63*t))*(1-exp(-2*t))':s=48000:d=${own}`,
    '-filter_complex',
    `[1:a]aresample=48000,adelay=${ms(callAt)}|${ms(callAt)},volume=1.6[c];` +
    `[2:a]afade=t=out:st=${hook - 0.5}:d=0.3[r];` +
    `[3:a]adelay=${ms(chimeAt)}|${ms(chimeAt)}[k];` +
    `[4:a]adelay=${ms(endAt)}|${ms(endAt)}[e];` +
    `[5:a]adelay=${ms(ownAt)}|${ms(ownAt)}[n];` +
    `[6:a]afade=t=in:d=0.4,afade=t=out:st=${own - 0.6}:d=0.6,adelay=${ms(ownAt - 0.2)}|${ms(ownAt - 0.2)}[p];` +
    `[r][c][k][e][n][p]amix=inputs=6:normalize=0,alimiter=limit=0.95,apad[a]`,
    '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-t', total.toFixed(3), '-movflags', '+faststart',
    path.join(outDir, `${S.id}.mp4`)]);
  console.log('done', `${S.id}.mp4`, total.toFixed(2) + 's');
})().catch(e => { console.error(e); process.exit(1); });
