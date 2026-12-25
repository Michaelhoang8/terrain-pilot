import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { BEAMS, between, blend, fitness, place, points, search, unpack, wrap } from './trail.js';

const trip = JSON.parse(readFileSync(new URL('trip.json', import.meta.url)));
const cm = unpack(new Uint8Array(gunzipSync(readFileSync(new URL('sweeps.gz', import.meta.url)))));
const near = (a, b, by = 1e-9) => assert.ok(Math.abs(a - b) < by, `${a} is not ${b}`);

test('every kept sweep unpacks to 180 sensible distances', () => {
  assert.equal(cm.length, trip.clock.length * BEAMS);
  assert.ok(cm.every((v) => v < 1500));
  assert.ok(points(cm, 0).length > 100);
});

test('a move undone puts a point back where it was', () => {
  const a = [1, 2, 0.7], b = [-3, 4, -2.9], move = between(a, b);
  const [[x, y]] = place(place([[5, 6]], move), a), [[u, v]] = place([[5, 6]], b);
  near(x, u); near(y, v); near(wrap(a[2] + move[2] - b[2]), 0);
});

test('a perfect match scores 1 and a metre off scores much less', () => {
  const room = points(cm, 1000), score = fitness(room);
  near(score(room), 1);
  assert.ok(score(place(room, [1, 0.6, 0])) < 0.5);
});

test('the search finds its way back from each puzzle’s start', () => {
  for (const [a, b, start] of [[400, 404, [0.9, -0.7, 0.3]], [2000, 2004, [-0.8, 0.9, -0.35]], [572, 1780, [0.9, 0.8, 0.4]]]) {
    const truth = between(trip.rooms[a], trip.rooms[b]);
    const steps = search(points(cm, a), points(cm, b), truth.map((v, k) => v + start[k])), end = steps.at(-1).pose;
    assert.ok(Math.hypot(end[0] - truth[0], end[1] - truth[1]) < 0.1, `${a} ${b}`);
    assert.ok(Math.abs(wrap(end[2] - truth[2])) < 0.05);
  }
});

test('blending turns the short way round', () => {
  const [[, , h]] = blend([[0, 0, 3]], [[0, 0, -3]], 0.5);
  near(Math.abs(wrap(h)), Math.PI, 1e-6);
});

test('each way of keeping track beats the one before', () => {
  const { wheels, walls, rooms } = trip.score;
  assert.ok(wheels.metres > 5 * walls.metres && walls.metres > 5 * rooms.metres);
  assert.ok(rooms.metres < 0.031);
});
