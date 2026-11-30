// Run: node play/test-display.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
const html = fs.readFileSync(new URL('./index.html', import.meta.url), 'utf8');
const gateSrc = html.match(/function makeFrameGate\(fps\)\{[\s\S]*?\n\}/)[0];
const makeFrameGate = new Function(gateSrc + '\nreturn makeFrameGate;')();
for (const hz of [30, 60, 75, 90, 120, 144, 240]) {
  const gate = makeFrameGate(60);
  let frames = 0;
  for (let n = 0; n < hz * 10; n++) {
    const time = n * 1000 / hz + (n % 2 ? 0.3 : 0);
    if (gate(time)) frames++;
  }
  assert(Math.abs(frames - Math.min(60, hz) * 10) <= 2, hz + 'Hz: ' + frames);
}
const gate = makeFrameGate(60);
assert(gate(0));
assert(!gate(5));
assert(gate(1000)); // long pause: no catch-up burst
assert(!gate(1001));
gate(null); // visibility changes reset the deadline
assert(gate(1002));
const lower = makeFrameGate(30);
let frames = 0;
for (let n = 0; n < 600; n++) if (lower(n * 1000 / 60)) frames++;
assert.equal(frames, 300);
assert(html.includes('document.documentElement.requestFullscreen()'));
assert(html.includes('document.exitFullscreen()'));
assert(html.includes("document.addEventListener('fullscreenchange', updateFullscreen)"));
assert(html.includes('cfg.fullscreen = false;'));
console.log('display regression checks passed');
