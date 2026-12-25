"""Work out where a robot went from its laser and its wheels.

Three ways, each building on the last:
  wheels   add up the wheel counts
  walls    line each laser sweep up with the last few
  rooms    also spot places it has been before, then settle every pose at once

Poses are rows of x, y, heading in metres and radians.
"""

import math

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

BEAMS = np.radians(np.arange(180) - 90.0)
FAR = 15.0  # metres; anything longer means the laser saw nothing
CELL = 0.05


def wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def join(a, b):
    """Start at pose a, then move by b."""
    c, s = np.cos(a[..., 2]), np.sin(a[..., 2])
    x = a[..., 0] + c * b[..., 0] - s * b[..., 1]
    y = a[..., 1] + s * b[..., 0] + c * b[..., 1]
    return np.stack([x, y, wrap(a[..., 2] + b[..., 2])], -1)


def between(a, b):
    """The move that takes pose a to pose b."""
    c, s = np.cos(a[..., 2]), np.sin(a[..., 2])
    dx, dy = b[..., 0] - a[..., 0], b[..., 1] - a[..., 1]
    return np.stack([c * dx + s * dy, -s * dx + c * dy, wrap(b[..., 2] - a[..., 2])], -1)


def points(sweep):
    """One sweep as points around the robot, thinned so near walls don't dominate."""
    seen = (sweep > 0.1) & (sweep < FAR)
    xy = np.stack([sweep * np.cos(BEAMS), sweep * np.sin(BEAMS)], -1)[seen]
    if len(xy) == 0:
        return xy
    _, first = np.unique(np.floor(xy / CELL).astype(int), axis=0, return_index=True)
    return xy[np.sort(first)]


def place(xy, pose):
    c, s = math.cos(pose[2]), math.sin(pose[2])
    return xy @ np.array([[c, s], [-s, c]]) + pose[:2]


class Walls:
    """A blurry picture of the walls. Points that land on a wall score near 1."""

    def __init__(self, clouds, blur=0.08, cell=CELL, edge=1.0):
        xy = np.concatenate(clouds)
        self.cell, self.corner = cell, xy.min(0) - edge
        size = np.ceil((xy.max(0) + edge - self.corner) / cell).astype(int) + 1
        at = ((xy - self.corner) / cell).astype(int)
        hit = np.zeros(size, np.float32)
        hit[at[:, 0], at[:, 1]] = 1
        blurred = gaussian_filter(hit, blur / cell)
        # A straight wall one cell thick should score 1.
        self.picture = np.minimum(1, blurred / (cell / (blur * math.sqrt(2 * math.pi))))

    def score(self, xy, moves):
        """Average score of the points after each of many small shifts."""
        at = np.rint((xy[None] + moves[:, None] - self.corner) / self.cell - 0.5).astype(int)
        inside = ((at >= 0) & (at < self.picture.shape)).all(-1)
        at[~inside] = 0
        return (self.picture[at[..., 0], at[..., 1]] * inside).mean(1)


def shifts(reach, step):
    line = np.arange(-reach, reach + step / 2, step)
    return np.stack(np.meshgrid(line, line, indexing="ij"), -1).reshape(-1, 2)


def fit(walls, xy, guess, reach, turn, step, turn_step, tether=0.0):
    """Try every nearby position and heading, keep the best, then look closer."""
    best, pose = -1.0, np.array(guess, float)
    while True:
        base, moves = pose.copy(), shifts(reach, step)
        for angle in np.arange(-turn, turn + turn_step / 2, turn_step):
            tried = np.array([base[0], base[1], base[2] + angle])
            score = walls.score(place(xy, tried), moves)
            far = np.hypot(*(tried[:2] + moves - guess[:2]).T) + abs(wrap(tried[2] - guess[2]))
            score = score - tether * far
            k = int(np.argmax(score))
            if score[k] > best:
                best, pose = float(score[k]), np.array([*(tried[:2] + moves[k]), tried[2]])
        if step <= 0.0126:
            break
        reach, step, turn, turn_step = step, step / 2, turn_step, turn_step / 2
    pose[2] = wrap(pose[2])
    return pose, float(walls.score(place(xy, pose), np.zeros((1, 2)))[0])


def match_walls(wheels, clouds, last=20):
    """Follow the robot, lining each sweep up with the last few."""
    out = [wheels[0]]
    moves = between(wheels[:-1], wheels[1:])
    for i in range(1, len(wheels)):
        guess = join(out[-1], moves[i - 1])
        walls = Walls([place(clouds[j], out[j]) for j in range(max(0, i - last), i)])
        pose, score = fit(walls, clouds[i], guess, 0.2, 0.18, 0.05, 0.03, tether=0.1)
        out.append(pose if score > 0.3 else guess)
    return np.array(out)


def settle(poses, links, rounds=8):
    """Move every pose a little so that all the links agree as well as they can.

    links are (i, j, move from i to j, trust in metres, trust in radians, is a memory).
    A memory that disagrees badly with everything else loses its say.
    """
    x, n = poses.copy(), len(poses)
    i, j = np.array([k[0] for k in links]), np.array([k[1] for k in links])
    seen = np.array([k[2] for k in links])
    trust = np.array([[1 / k[3] ** 2, 1 / k[3] ** 2, 1 / k[4] ** 2] for k in links])
    memory = np.array([k[5] for k in links])
    for _ in range(rounds):
        off = between(x[i], x[j]) - seen
        off[:, 2] = wrap(off[:, 2])
        say = np.ones(len(links))
        size = (trust * off**2).sum(1)
        say[memory] = (9 / (9 + size[memory])) ** 2
        c, s = np.cos(x[i, 2]), np.sin(x[i, 2])
        dx, dy = x[j, 0] - x[i, 0], x[j, 1] - x[i, 1]
        zero, one = np.zeros_like(c), np.ones_like(c)
        a = np.array([[-c, -s, -s * dx + c * dy], [s, -c, -c * dx - s * dy], [zero, zero, -one]])
        b = np.array([[c, s, zero], [-s, c, zero], [zero, zero, one]])
        a, b = a.transpose(2, 0, 1), b.transpose(2, 0, 1)
        w = trust * say[:, None]
        rows, cols, vals, pull = [], [], [], np.zeros(3 * n)
        for p, jp in ((i, a), (j, b)):
            np.add.at(pull, (3 * p[:, None] + np.arange(3)), -np.einsum("kij,ki,ki->kj", jp, w, off))
            for q, jq in ((i, a), (j, b)):
                block = np.einsum("kia,ki,kib->kab", jp, w, jq)
                rows.append(np.broadcast_to((3 * p[:, None] + np.arange(3))[:, :, None], block.shape).ravel())
                cols.append(np.broadcast_to((3 * q[:, None] + np.arange(3))[:, None, :], block.shape).ravel())
                vals.append(block.ravel())
        # Hold the first pose still.
        rows.append(np.arange(3)), cols.append(np.arange(3)), vals.append(np.full(3, 1e9))
        big = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(3 * n, 3 * n))
        step = spsolve(big.tocsc(), pull).reshape(n, 3)
        x = x + step
        x[:, 2] = wrap(x[:, 2])
        if np.abs(step).max() < 1e-5:
            break
    return x, say


def remember_rooms(tracked, clouds, every=4, rest=60, reach=2.5, sure=0.62):
    """Go through the trip again. When a place looks familiar, tie the two visits."""
    n = len(tracked)
    links = [(i, i + 1, between(tracked[i], tracked[i + 1]), 0.02, 0.01, False) for i in range(n - 1)]
    poses, memories, waiting = tracked.copy(), [], 0
    for i in range(rest, n, every):
        far = np.hypot(*(poses[: i - rest, :2] - poses[i, :2]).T)
        turned = np.abs(wrap(poses[: i - rest, 2] - poses[i, 2]))
        close = np.flatnonzero((far < reach) & (turned < 1.2))
        if len(close) == 0:
            continue
        old = int(close[np.argmin(far[close] + turned[close])])
        near = range(max(0, old - 8), min(i - rest, old + 9))
        walls = Walls([place(clouds[k], poses[k]) for k in near])
        pose, score = fit(walls, clouds[i], poses[i], 1.2, 0.35, 0.1, 0.05)
        if score > sure:
            memories.append((old, i, between(poses[old], pose), 0.05, 0.02, True))
            waiting += 1
        if waiting >= 5:
            poses, _ = settle(poses, links + memories, 4)
            waiting = 0
    poses, say = settle(poses, links + memories, 30)
    kept = [m[:2] for m, s in zip(memories, say[len(links) :], strict=True) if s > 0.25]
    return poses, kept
