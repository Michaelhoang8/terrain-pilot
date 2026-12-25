"""Drive the recorded trip again, and check the pieces on made-up rooms."""

import json
import unittest
from pathlib import Path

import numpy as np

from trails import build, record, slam

ROOT = Path(__file__).resolve().parents[1]


def look(pose, walls):
    """What the laser would read in a room made of straight walls."""
    out = np.full(180, 80.0)
    for k, beam in enumerate(slam.BEAMS + pose[2]):
        ray = np.array([np.cos(beam), np.sin(beam)])
        for start, end in walls:
            side = np.subtract(end, start)
            bottom = ray[0] * side[1] - ray[1] * side[0]
            if abs(bottom) < 1e-12:
                continue
            gap = np.subtract(start, pose[:2])
            far = (gap[0] * side[1] - gap[1] * side[0]) / bottom
            along = (gap[0] * ray[1] - gap[1] * ray[0]) / bottom
            if far > 0 and 0 <= along <= 1:
                out[k] = min(out[k], far)
    return out


ROOM = [
    ((0, 0), (9, 0)),
    ((9, 0), (9, 6)),
    ((9, 6), (0, 6)),
    ((0, 6), (0, 0)),
    ((3, 0), (3, 1.5)),
    ((6, 6), (6, 4.2)),
]


class TrailTests(unittest.TestCase):
    def test_moves_join_and_undo(self):
        a, b = np.array([1.0, 2.0, 3.0]), np.array([-4.0, 0.5, -2.5])
        np.testing.assert_allclose(slam.join(a, slam.between(a, b)), b, atol=1e-12)

    def test_a_made_up_drive_with_bad_wheels_is_put_right(self):
        turn = np.linspace(0, 4 * np.pi, 150)
        path = np.stack([4.5 + 2.6 * np.cos(turn), 3 + 1.4 * np.sin(turn)], -1)
        step = np.gradient(path, axis=0)
        truth = np.column_stack([path, np.arctan2(step[:, 1], step[:, 0])])
        clouds = [slam.points(look(p, ROOM)) for p in truth]
        moves = slam.between(truth[:-1], truth[1:])
        moves[:, 2] += 0.02  # the wheels pull to one side
        wheels = [truth[0]]
        for move in moves:
            wheels.append(slam.join(wheels[-1], move))
        walls = slam.match_walls(np.array(wheels), clouds)
        rooms, ties = slam.remember_rooms(walls, clouds)

        def miss(poses):
            return np.hypot(*(poses[:, :2] - truth[:, :2]).T).max()

        self.assertGreater(miss(np.array(wheels)), 2)
        self.assertLess(miss(walls), 0.15)
        self.assertLess(miss(rooms), 0.1)
        self.assertGreater(len(ties), 10)

    def test_settling_shares_out_a_gap_and_ignores_a_false_memory(self):
        square = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0], [4, 0.4, 0]], float)
        links = [(i, i + 1, np.array([1.0, 0.1, 0]), 0.1, 0.1, False) for i in range(4)]
        poses, _ = slam.settle(square, [*links, (0, 4, np.array([4.0, 0, 0]), 0.01, 0.1, False)])
        self.assertAlmostEqual(poses[4][1], 0, delta=0.02)
        poses, say = slam.settle(square, [*links, (0, 4, np.array([-30.0, 9, 2]), 0.01, 0.1, True)])
        self.assertLess(say[-1], 0.01)
        self.assertAlmostEqual(poses[4][0], 4, delta=0.1)

    def test_the_real_drive_comes_out_the_same_again(self):
        sweeps, trip = record.load()
        clouds = [slam.points(s) for s in sweeps]
        walls = slam.match_walls(np.array(trip["wheels"]), clouds)
        rooms, ties = slam.remember_rooms(walls, clouds)
        # Matching walls alone can wander differently on another machine.
        # Once the rooms are tied together, the building has to come out the same.
        gap = np.hypot(*(rooms[:, :2] - np.array(trip["rooms"])[:, :2]).T)
        self.assertLess(np.median(gap), 0.05)
        self.assertLess(gap.max(), 0.5)
        self.assertGreater(len(ties), 250)

    def test_the_committed_page_is_current(self):
        page = (ROOT / "trails/index.html").read_text(encoding="utf-8")
        self.assertEqual(page, build.page())
        self.assertLess(json.loads((ROOT / "trails/trip.json").read_text())["score"]["rooms"]["metres"], 0.031)


if __name__ == "__main__":
    unittest.main()
