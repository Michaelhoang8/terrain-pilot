// Laser sweeps, where they were taken from, and how well two of them line up. No page code in here.

export const BEAMS = 180, FAR = 1500; // centimetres

// The file holds the change from each beam to the next, in centimetres.
export function unpack(bytes) {
  const cm = new Uint16Array(bytes.slice().buffer);
  for (let i = 0; i < cm.length; i++) if (i % BEAMS) cm[i] += cm[i - 1];
  return cm;
}

// One sweep as points around the robot, in metres. The laser looks from its right to its left.
export function points(cm, sweep) {
  const out = [];
  for (let b = 0; b < BEAMS; b++) {
    const far = cm[sweep * BEAMS + b];
    if (far <= 10 || far >= FAR) continue;
    const a = ((b - 90) * Math.PI) / 180;
    out.push([(far / 100) * Math.cos(a), (far / 100) * Math.sin(a)]);
  }
  return out;
}

export const wrap = (a) => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));

export function place(xy, [x, y, h]) {
  const c = Math.cos(h), s = Math.sin(h);
  return xy.map(([a, b]) => [x + c * a - s * b, y + s * a + c * b]);
}

// The move that takes pose a to pose b.
export function between(a, b) {
  const c = Math.cos(a[2]), s = Math.sin(a[2]), dx = b[0] - a[0], dy = b[1] - a[1];
  return [c * dx + s * dy, -s * dx + c * dy, wrap(b[2] - a[2])];
}

// How well points sit on a set of walls, from 0 to 1. Within about 10 cm counts.
export function fitness(walls, blur = 0.1) {
  const size = 0.3, bins = new Map(), key = (x, y) => `${Math.floor(x / size)},${Math.floor(y / size)}`;
  for (const p of walls) { const k = key(...p); bins.has(k) ? bins.get(k).push(p) : bins.set(k, [p]); }
  return (xy) => {
    let sum = 0;
    for (const [x, y] of xy) {
      let near = size * size;
      for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) {
        for (const [a, b] of bins.get(key(x + i * size, y + j * size)) || []) near = Math.min(near, (a - x) ** 2 + (b - y) ** 2);
      }
      sum += Math.exp(-near / (2 * blur * blur));
    }
    return xy.length ? sum / xy.length : 0;
  };
}

// Try nearby places and headings, keep whatever fits best, then look closer. Returns every better guess on the way.
export function search(walls, xy, start) {
  const wide = fitness(walls, 0.25), fine = fitness(walls, 0.1), found = [{ pose: start, score: fine(place(xy, start)) }];
  let pose = start;
  for (const [reach, step, turn, turnStep, score] of [[1.2, 0.2, 0.5, 0.1, wide], [0.2, 0.05, 0.1, 0.02, fine], [0.04, 0.01, 0.02, 0.004, fine]]) {
    let best = -1, centre = pose;
    for (let h = -turn; h <= turn + 1e-9; h += turnStep) {
      for (let x = -reach; x <= reach + 1e-9; x += step) for (let y = -reach; y <= reach + 1e-9; y += step) {
        const tried = [centre[0] + x, centre[1] + y, wrap(centre[2] + h)], got = score(place(xy, tried));
        if (got > best + 1e-9) { best = got; pose = tried; found.push({ pose, score: fine(place(xy, pose)) }); }
      }
    }
  }
  return found;
}

// Part of the way from one set of poses to another.
export function blend(a, b, t) {
  return a.map((p, i) => [p[0] + (b[i][0] - p[0]) * t, p[1] + (b[i][1] - p[1]) * t, p[2] + wrap(b[i][2] - p[2]) * t]);
}
