"""Independent geometric boundaries for the authored plant and map decoding."""

import math
import random
import unittest

from pilot.contract import request
from pilot.geometry import integrate, swept_step
from pilot.map import Map, pgm


class GeometryTests(unittest.TestCase):
    def grid(self):
        world = Map.__new__(Map)
        world.width = world.height = 10
        world.origin, world.resolution = (0.0, 0.0), 1.0
        world.cells = [0] * 100
        world.cells[55] = 100
        return world

    def test_exact_rectangle_distance_and_unknown(self):
        world = self.grid()
        self.assertAlmostEqual(world.clearance(4.8, 4.8), math.sqrt(0.08))
        self.assertEqual(world.clearance(5.2, 5.2), 0)
        self.assertAlmostEqual(world.clearance(0.1, 2), 0.1)
        world.cells[55] = -1
        self.assertEqual(world.clearance(5.2, 5.2), 0)
        self.assertEqual(world.clearance(-0.01, 1), 0)

    def test_swept_guard_does_not_teleport_through_wall(self):
        world = self.grid()
        pose = [4.87, 5.5, 0]
        final, accepted, clearance, slack = swept_step(world, pose, [0.5, 0], 0.1)
        self.assertFalse(accepted)
        self.assertEqual(final, pose)
        self.assertLess(clearance - slack, 0.12)
        self.assertTrue(swept_step(world, [4, 5.5, 0], [0.5, 0], 0.1)[1])

    def test_exact_arc_matches_independent_midpoint_quadrature(self):
        rng = random.Random(119)
        for _ in range(80):
            pose = [
                rng.uniform(-2, 2),
                rng.uniform(-2, 2),
                rng.uniform(-math.pi, math.pi),
            ]
            v, w, dt = (
                rng.uniform(-0.5, 0.5),
                rng.uniform(-2, 2),
                rng.uniform(0.001, 0.1),
            )
            x, y, angle = pose
            step = dt / 2000
            for k in range(2000):
                midpoint = angle + w * (k + 0.5) * step
                x += v * step * math.cos(midpoint)
                y += v * step * math.sin(midpoint)
            actual = integrate(pose, [v, w], dt)
            self.assertAlmostEqual(actual[0], x, delta=1e-10)
            self.assertAlmostEqual(actual[1], y, delta=1e-10)
            self.assertAlmostEqual(
                math.sin(actual[2]), math.sin(angle + w * dt), delta=1e-14
            )

    def test_input_is_not_mutated_and_commands_are_bounded(self):
        pose, velocity = [1.0, 2.0, 3.0], [0.1, 0.2]
        integrate(pose, velocity, 0.02)
        self.assertEqual(pose, [1.0, 2.0, 3.0])
        self.assertEqual(velocity, [0.1, 0.2])
        for command, dt in [
            ([0.51, 0], 0.1),
            ([0, 2.01], 0.1),
            ([0, 0], 0.11),
            ([math.nan, 0], 0.1),
        ]:
            with self.assertRaises(ValueError):
                integrate(pose, command, dt)

    def test_near_zero_turn_avoids_subtractive_cancellation(self):
        # Independently integrate with Simpson weights; these deliberately hit
        # both sides of the former 1e-9 angular cutoff and the straight limit.
        for yaw in (-math.pi, -1.4, 0.0, 0.8, math.pi):
            for angular in (
                -1e-8,
                -1.0001e-9,
                -1e-9,
                -0.9999e-9,
                0,
                0.9999e-9,
                1e-9,
                1.0001e-9,
                1e-8,
            ):
                for linear in (-0.5, 0.0, 0.5):
                    pose, dt = [0.2, -0.3, yaw], 0.1
                    angles = [yaw + angular * dt * i / 100 for i in range(101)]
                    weights = [
                        1 if i in (0, 100) else 4 if i % 2 else 2 for i in range(101)
                    ]
                    x = pose[0] + linear * dt / 300 * math.fsum(
                        w * math.cos(a) for w, a in zip(weights, angles)
                    )
                    y = pose[1] + linear * dt / 300 * math.fsum(
                        w * math.sin(a) for w, a in zip(weights, angles)
                    )
                    actual = integrate(pose, [linear, angular], dt)
                    self.assertAlmostEqual(actual[0], x, delta=2e-15)
                    self.assertAlmostEqual(actual[1], y, delta=2e-15)

    def test_pgm_preserves_binary_whitespace_samples(self):
        self.assertEqual(
            pgm(b"P5\n# comment\n2 2\n255\n\x0a\x20\x0d\xff"),
            (2, 2, b"\x0a\x20\x0d\xff"),
        )
        for raw in [
            b"P2\n1 1\n255\n0",
            b"P5\n2 2\n255\n\x00",
            b"P5\n1 1\n65535\nxx",
            b"P5\n# missing",
        ]:
            with self.assertRaises(ValueError):
                pgm(raw)

    def test_source_map_and_coordinate_orientation(self):
        world = Map()
        self.assertEqual((world.width, world.height), (384, 384))
        self.assertEqual(len(world.cells), 147456)
        self.assertEqual(world.cell(0, -1), 100)
        self.assertGreater(world.clearance(-1.5, -1.5), 0.3)
        self.assertGreater(world.clearance(1.5, 1.5), 0.3)
        self.assertEqual(world.cell(10, 10), -1)

    def test_request_rejects_coercion_and_unknown_fields(self):
        valid = {
            "scenario": "nominal",
            "planner": "AStar",
            "start": [-1.5, -1.5],
            "goal": [1.5, 1.5],
        }
        self.assertEqual(request(valid), valid)
        for bad in [
            {**valid, "extra": 1},
            {**valid, "scenario": []},
            {**valid, "start": [True, 1]},
            {**valid, "goal": [10**1000, 0]},
            {**valid, "start": [float("inf"), 0]},
        ]:
            with self.assertRaises(ValueError):
                request(bad)


if __name__ == "__main__":
    unittest.main()
