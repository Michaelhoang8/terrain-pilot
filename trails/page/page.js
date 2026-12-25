const $ = (id) => document.getElementById(id);
const trip = JSON.parse($('trip').textContent), COUNT = trip.clock.length;
const zipped = Uint8Array.from(atob($('sweeps').textContent), (c) => c.charCodeAt(0));
const cm = unpack(new Uint8Array(await new Response(new Blob([zipped]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()));
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const WAYS = {
  wheels: {
    name: 'Count the wheels', shape: '<circle cx="19" cy="19" r="18" fill="#2f9e44"/>',
    say: 'Every turn is a little off, and the next one starts from there. Soon the robot is drawing rooms on top of rooms.',
  },
  walls: {
    name: 'Line up the walls', shape: '<path d="M1 1h36v36H1z" fill="#1565c0"/>',
    say: 'Slide each laser sweep until it matches the last twenty. Now it looks like a building, but look at the hallways: some are there two or three times.',
  },
  rooms: {
    name: 'Remember the rooms', shape: '<path d="M19 0l19 19-19 19L0 19z" fill="#14213d"/>',
    say: 'Notice when you’re back somewhere, and fix the whole drive to agree. Offices, desks, even table legs come out sharp.',
  },
};
const distance = (m) => (m < 0.1 ? `${(m * 100).toFixed(1)} cm` : m < 1 ? `${Math.round(m * 100)} cm` : `${m.toFixed(1)} m`);
let way = 'wheels', upto = COUNT - 1, frame = 0;

// A map in two layers, so white ground never covers a wall.
class Map2 {
  constructor(canvas) {
    this.canvas = canvas; this.c = canvas.getContext('2d'); this.w = canvas.width; this.h = canvas.height;
    this.ground = Object.assign(document.createElement('canvas'), { width: this.w, height: this.h }).getContext('2d');
    this.walls = Object.assign(document.createElement('canvas'), { width: this.w, height: this.h }).getContext('2d');
    this.trees = this.forest();
  }
  forest() {
    const f = Object.assign(document.createElement('canvas'), { width: this.w, height: this.h }).getContext('2d');
    f.fillStyle = '#1f5b4a'; f.fillRect(0, 0, this.w, this.h); f.fillStyle = '#19503f';
    for (let y = 20, r = 0; y < this.h + 40; y += 38, r++) for (let x = (r % 2) * 26; x < this.w + 26; x += 52) {
      const j = Math.sin(x * 12.9 + y * 78.2) * 6; f.beginPath(); f.moveTo(x + j, y - 20); f.lineTo(x + 11 + j, y + 8); f.lineTo(x - 11 + j, y + 8); f.fill();
    }
    return f.canvas;
  }
  look(sets) {
    const all = sets.flat(), xs = all.map((p) => p[0]), ys = all.map((p) => p[1]), pad = 5.5;
    const [x0, x1, y0, y1] = [Math.min(...xs) - pad, Math.max(...xs) + pad, Math.min(...ys) - pad, Math.max(...ys) + pad];
    this.k = Math.min(this.w / (x1 - x0), this.h / (y1 - y0)); this.ox = this.w / 2 - (this.k * (x0 + x1)) / 2; this.oy = this.h / 2 + (this.k * (y0 + y1)) / 2;
  }
  at(x, y) { return [this.ox + this.k * x, this.oy - this.k * y]; }
  clear() { this.ground.clearRect(0, 0, this.w, this.h); this.walls.clearRect(0, 0, this.w, this.h); }
  sweep(pose, i) {
    const xy = place(points(cm, i), pose), g = this.ground, w = this.walls, size = Math.max(2, this.k * 0.05);
    g.fillStyle = '#fff'; g.beginPath(); g.moveTo(...this.at(pose[0], pose[1]));
    for (const p of xy) g.lineTo(...this.at(...p));
    g.fill(); w.fillStyle = '#14213d';
    for (const p of xy) { const [a, b] = this.at(...p); w.fillRect(a - size / 2, b - size / 2, size, size); }
  }
  show(over) { this.c.drawImage(this.trees, 0, 0); this.c.drawImage(this.ground.canvas, 0, 0); this.c.drawImage(this.walls.canvas, 0, 0); over(this.c); }
  line(poses, color, wide) {
    const c = this.c; c.strokeStyle = color; c.lineWidth = wide; c.lineJoin = 'round'; c.beginPath();
    poses.forEach((p, i) => c[i ? 'lineTo' : 'moveTo'](...this.at(p[0], p[1]))); c.stroke();
  }
  robot(pose) {
    const c = this.c, [x, y] = this.at(pose[0], pose[1]);
    c.save(); c.translate(x, y); c.rotate(-pose[2]);
    c.fillStyle = '#e4322b'; c.strokeStyle = '#fff'; c.lineWidth = 5;
    c.beginPath(); c.moveTo(28, 0); c.lineTo(-17, 18); c.lineTo(-9, 0); c.lineTo(-17, -18); c.closePath(); c.stroke(); c.fill(); c.restore();
  }
}

const big = new Map2($('map'));
let drawn = -1;
function paint() {
  const poses = trip[way];
  if (upto < drawn || drawn < 0) { big.clear(); drawn = -1; }
  while (drawn < upto) { drawn++; big.sweep(poses[drawn], drawn); }
  big.show((c) => {
    if (upto < COUNT - 1) {
      c.fillStyle = 'rgba(255,198,41,.5)'; c.beginPath(); c.moveTo(...big.at(...poses[upto]));
      for (const p of place(points(cm, upto), poses[upto])) c.lineTo(...big.at(...p));
      c.fill();
    }
    big.line(poses.slice(0, upto + 1), '#e4322b', 3.5); big.robot(poses[upto]);
  });
  $('time').value = upto; $('when').textContent = `${Math.floor(trip.clock[upto] / 60)} min`;
}
function choose(next) {
  way = next; drawn = -1; big.look([trip[way]]);
  document.querySelectorAll('.sign').forEach((b) => b.setAttribute('aria-pressed', b.dataset.way === way));
  $('say').textContent = WAYS[way].say; paint();
}
function drive() {
  if (frame) { cancelAnimationFrame(frame); frame = 0; $('play').textContent = 'Drive'; return; }
  if (upto >= COUNT - 1) { upto = 0; drawn = -1; }
  $('play').textContent = 'Stop';
  const from = upto, began = performance.now();
  const tick = (t) => {
    upto = Math.min(COUNT - 1, from + Math.round(((t - began) / 16000) * COUNT)); paint();
    if (upto < COUNT - 1) frame = requestAnimationFrame(tick); else { frame = 0; $('play').textContent = 'Drive again'; }
  };
  frame = requestAnimationFrame(tick);
}

// Line up two sweeps by hand.
const PUZZLES = [
  { name: 'A step later', a: 400, b: 404, start: [0.9, -0.7, 0.3] },
  { name: 'Turning a corner', a: 2000, b: 2004, start: [-0.8, 0.9, -0.35] },
  { name: 'Same hall, 19 minutes later', a: 572, b: 1780, start: [0.9, 0.8, 0.4] },
];
let puzzle, blue, red, pose, truth, rate, run = 0, S = 74, mid = [3, 0];
function start(i) {
  cancelAnimationFrame(run); puzzle = PUZZLES[i];
  blue = points(cm, puzzle.a); red = points(cm, puzzle.b); rate = fitness(blue);
  truth = between(trip.rooms[puzzle.a], trip.rooms[puzzle.b]);
  const all = [...blue, ...place(red, truth), [0, 0]], low = [0, 1].map((k) => Math.min(...all.map((p) => p[k]))), high = [0, 1].map((k) => Math.max(...all.map((p) => p[k])));
  mid = [0, 1].map((k) => (low[k] + high[k]) / 2); S = Math.min(1180 / (high[1] - low[1] + 1), 900 / (high[0] - low[0] + 1));
  pose = truth.map((v, k) => v + puzzle.start[k]);
  $('puzzles').innerHTML = PUZZLES.map((p, k) => `<button class="plain" data-puzzle="${k}" aria-pressed="${k === i}">${p.name}</button>`).join('');
  hand();
}
const seen = $('fit'), spot = ([x, y]) => [650 - (y - mid[1]) * S, 490 - (x - mid[0]) * S];
function hand() {
  const c = seen.getContext('2d'); c.clearRect(0, 0, 1300, 980);
  const ring = (xy, from, fill, dot) => {
    c.beginPath(); c.moveTo(...spot(from)); for (const p of xy) c.lineTo(...spot(p)); c.fillStyle = fill; c.fill();
    c.fillStyle = dot; for (const p of xy) { const [a, b] = spot(p); c.beginPath(); c.arc(a, b, 6, 0, 7); c.fill(); }
  };
  ring(blue, [0, 0], 'rgba(255,255,255,.75)', '#1565c0');
  const moved = place(red, pose); ring(moved, pose, 'rgba(228,50,43,.13)', '#e4322b');
  for (const [p, h, ink] of [[[0, 0], 0, '#1565c0'], [pose, pose[2], '#e4322b']]) {
    const [x, y] = spot(p); c.save(); c.translate(x, y); c.rotate(-h); c.fillStyle = ink; c.strokeStyle = '#fff'; c.lineWidth = 5;
    c.beginPath(); c.moveTo(0, -28); c.lineTo(18, 17); c.lineTo(0, 9); c.lineTo(-18, 17); c.closePath(); c.stroke(); c.fill(); c.restore();
  }
  const fit = Math.round(rate(moved) * 100), off = Math.hypot(pose[0] - truth[0], pose[1] - truth[1]), turned = Math.abs((wrap(pose[2] - truth[2]) * 180) / Math.PI);
  $('percent').textContent = `${fit}% match`; $('meter').style.width = `${fit}%`;
  $('miss').textContent = off < 0.1 && turned < 3 ? `Got it. You’re ${distance(off)} from the full answer.` : `${distance(off)} and ${Math.round(turned)}° from the full answer`;
}
let grab = null;
const inside = (e) => { const b = seen.getBoundingClientRect(), k = 1300 / b.width; return [mid[0] + (490 - (e.clientY - b.top) * k) / S, mid[1] + (650 - (e.clientX - b.left) * k) / S]; };
seen.onpointerdown = (e) => { cancelAnimationFrame(run); seen.setPointerCapture(e.pointerId); const p = inside(e); grab = [p[0] - pose[0], p[1] - pose[1]]; };
seen.onpointermove = (e) => { if (grab) { const p = inside(e); pose = [p[0] - grab[0], p[1] - grab[1], pose[2]]; hand(); } };
seen.onpointerup = seen.onpointercancel = () => { grab = null; };
const nudge = (x, y, h) => { cancelAnimationFrame(run); pose = [pose[0] + x, pose[1] + y, wrap(pose[2] + h)]; hand(); };
seen.onkeydown = (e) => {
  const m = { ArrowUp: [0.03, 0, 0], ArrowDown: [-0.03, 0, 0], ArrowLeft: [0, 0.03, 0], ArrowRight: [0, -0.03, 0], q: [0, 0, 0.02], e: [0, 0, -0.02] }[e.key];
  if (m) { e.preventDefault(); nudge(...m); }
};
function solve() {
  cancelAnimationFrame(run); const steps = search(blue, red, pose);
  if (still) { pose = steps.at(-1).pose; return hand(); }
  const began = performance.now(), tick = (t) => {
    const k = Math.min(steps.length - 1, Math.floor((t - began) / 55)); pose = steps[k].pose; hand();
    if (k < steps.length - 1) run = requestAnimationFrame(tick);
  };
  run = requestAnimationFrame(tick);
}

// Pull the strings tight.
const small = new Map2($('rope')); let tug = 0;
small.look([trip.walls, trip.rooms]);
function rope(t) {
  const poses = blend(trip.walls, trip.rooms, t); small.clear();
  for (let i = 0; i < COUNT; i += 3) small.sweep(poses[i], i);
  small.show((c) => {
    small.line(poses, '#e4322b', 2.5); c.strokeStyle = '#ffc629'; c.lineWidth = 5;
    for (const [a, b] of trip.ties) { c.beginPath(); c.moveTo(...small.at(...poses[a])); c.lineTo(...small.at(...poses[b])); c.stroke(); }
  });
  $('tight').value = t * 100;
}
function pull() {
  cancelAnimationFrame(tug); const to = $('tight').value > 50 ? 0 : 1; $('tug').textContent = to ? 'Let go' : 'Pull';
  if (still) return rope(to);
  const began = performance.now(), tick = (t) => {
    const s = Math.min(1, (t - began) / 2600), e = s * s * (3 - 2 * s); rope(to ? e : 1 - e); if (s < 1) tug = requestAnimationFrame(tick);
  };
  tug = requestAnimationFrame(tick);
}

$('signs').innerHTML = Object.entries(WAYS).map(([key, w]) => `<button class="sign" data-way="${key}"><svg viewBox="0 0 38 38" aria-hidden="true">${w.shape}</svg><b>${w.name}</b><span>Off by ${distance(trip.score[key].metres)}</span></button>`).join('');
$('time').max = COUNT - 1; $('ties').textContent = trip.ties.length; $('checked').textContent = trip.checked.toLocaleString('en-CA'); $('best').textContent = distance(trip.score.rooms.metres);
$('signs').onclick = (e) => { const b = e.target.closest('.sign'); if (b) choose(b.dataset.way); };
$('time').oninput = () => { if (frame) drive(); upto = +$('time').value; paint(); };
$('play').onclick = drive;
$('puzzles').onclick = (e) => { const b = e.target.closest('button'); if (b) start(+b.dataset.puzzle); };
$('left').onclick = () => nudge(0, 0, 0.05); $('right').onclick = () => nudge(0, 0, -0.05); $('solve').onclick = solve;
$('tight').oninput = () => { cancelAnimationFrame(tug); rope($('tight').value / 100); };
$('tug').onclick = pull;
choose('wheels'); start(0); rope(0);
window.trail = { choose, start, solve: () => { pose = search(blue, red, pose).at(-1).pose; hand(); return $('percent').textContent + ' ' + $('miss').textContent; }, rope, to: (i) => { upto = i; paint(); } };
