// Frame-by-frame recording of ava4 (no dropped frames, any machine speed). Starts headless Chrome (muted, Metal),
// opens index.html in recording mode with &frames=1, steps the page one frame at a time, pipes the JPEG frames to
// ffmpeg and adds the original song file as the audio track (frame k shows song time k/fps, so it is in sync).
//
// Usage (Node 22+, with the repo served at http://localhost:8000, e.g. `python3 -m http.server`):
//   node scripts/record_frames.mjs "<query>" out.mp4 [seconds]
//   e.g. node scripts/record_frames.mjs "cast=Janine&env=club&song=Night Shift Shuffle&dpr=3" janine_club.mp4
// The query takes the recording-mode keys (cast, env, song, dance, dist, ty, phi, dpr, fps); rec=1&frames=1 are
// added. Without dance= the choreographer picks moves to the song. [seconds] caps the length (default: whole song).
import { spawn } from 'node:child_process';
import { mkdtempSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const [query, out, capS] = process.argv.slice(2);
if (!query || !out) { console.error('usage: record_frames.mjs "<query>" out.mp4 [seconds]'); process.exit(1); }
const repo = join(dirname(fileURLToPath(import.meta.url)), '..');
const params = new URLSearchParams(query);
const songFile = readdirSync(join(repo, 'songs')).find(f => f.replace(/\.[^.]+$/, '').toLowerCase() === (params.get('song') || '').toLowerCase());
if (!songFile) { console.error('song not found in songs/:', params.get('song')); process.exit(1); }
const port = 9300 + Math.floor(Math.random() * 600);
const chrome = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', '--mute-audio',
  `--user-data-dir=${mkdtempSync(join(tmpdir(), 'ava4-rec-'))}`, `--remote-debugging-port=${port}`, '--use-angle=metal',
  '--autoplay-policy=no-user-gesture-required', '--window-size=800,900', 'about:blank'], { stdio: 'ignore' });
const quit = code => { try { chrome.kill(); } catch (_) {} process.exit(code); };
process.on('SIGINT', () => quit(130));
const sleep = ms => new Promise(r => setTimeout(r, ms));

let tabs;
for (let i = 0; i < 40 && !tabs; i++) { await sleep(500); try { tabs = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); } catch (_) {} }
const ws = new WebSocket(tabs.find(t => t.type === 'page').webSocketDebuggerUrl);
let id = 0; const pend = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
await new Promise(r => ws.onopen = r);
const send = (method, p = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params: p })); });
const ev = async expr => {
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || 'page error');
  return r.result?.result?.value;
};
await send('Page.navigate', { url: `http://localhost:8000/?rec=1&frames=1&${params}` });
let info;
for (let i = 0; i < 300 && !info; i++) { await sleep(1000); info = await ev("document.title === 'REC READY' ? window.recInfo : null").catch(() => null); }
if (!info) { console.error('page never got ready (title:', await ev('document.title'), ')'); quit(1); }
const n = Math.ceil(Math.min(info.duration, capS ? +capS : Infinity) * info.fps);
console.log(`${info.name}: ${info.size.join('x')}, ${info.fps} fps, ${n} frames, audio ${songFile}`);

const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(info.fps), '-i', '-',
  '-i', join(repo, 'songs', songFile), '-map', '0:v', '-map', '1:a', '-t', String(n / info.fps),
  '-c:v', 'libx264', '-preset', 'slow', '-crf', '12', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '256k', out], { stdio: ['pipe', 'inherit', 'inherit'] });
const t0 = Date.now();
for (let k = 0; k < n; k++) {
  const url = await ev('window.recStep(0.96)');
  if (!ff.stdin.write(Buffer.from(url.slice(url.indexOf(',') + 1), 'base64'))) await new Promise(r => ff.stdin.once('drain', r));
  if (k % (info.fps * 10) === 0) console.log(`frame ${k}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)} s`);
}
ff.stdin.end();
await new Promise(r => ff.on('close', r));
console.log(`wrote ${out} in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
quit(0);
