"""Execute the actual action methods with controlled delayed ROS future doubles.

ROS is unavailable on the Windows host; this extracts unchanged method ASTs.
The separate native lifecycle drill exercises real middleware and action UUIDs.
"""

import ast
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest


class ActionAcceptance(unittest.TestCase):
    def prepare(self, directory, event="user", never_accept=False, discovery="ready"):
        state = SimpleNamespace(
            clock=0.0,
            ticks=0,
            cancellations=0,
            result_due=None,
            destroyed=False,
            dispatched=0,
        )

        class Future:
            def __init__(self, value, ready=lambda: True):
                self.value, self.ready = value, ready

            def done(self):
                return self.ready()

            def result(self):
                return self.value

        class Handle:
            accepted = True
            goal_id = SimpleNamespace(uuid=bytes(range(16)))

            def cancel_goal_async(self):
                state.cancellations += 1
                state.result_due = state.ticks + 1
                return Future(
                    SimpleNamespace(return_code=0, goals_canceling=[self.goal_id])
                )

            def get_result_async(self):
                return Future(
                    SimpleNamespace(status=5, result=SimpleNamespace(error_code=0)),
                    lambda: state.result_due is not None
                    and state.ticks >= state.result_due,
                )

        class Client:
            def __init__(self, *_):
                pass

            def wait_for_server(self, **_):
                if discovery == "cancel":
                    (directory / "cancel").write_text("requested during discovery")
                return discovery != "timeout"

            def send_goal_async(self, *_args, **_kwargs):
                state.dispatched += 1
                return Future(Handle(), lambda: not never_accept and state.ticks >= 3)

            def destroy(self):
                state.destroyed = True

        def spin_once(node, **_):
            state.ticks += 1
            state.clock += 0.025
            if state.ticks == 1:
                if event == "user":
                    (directory / "cancel").write_text("requested")
                elif event == "owner_lost":
                    node.owner_lost = True

        source = Path(__file__).resolve().parents[1] / "pilot/ros_run.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        original = next(
            item
            for item in tree.body
            if isinstance(item, ast.ClassDef) and item.name == "Qualification"
        )
        names = {"check_cancel", "spin", "wait", "cancel_action", "follow"}
        body = [
            item
            for item in original.body
            if isinstance(item, ast.FunctionDef) and item.name in names
        ]
        selected = ast.ClassDef(
            name="Qualification", bases=[], keywords=[], body=body, decorator_list=[]
        )
        module = ast.fix_missing_locations(ast.Module(body=[selected], type_ignores=[]))
        namespace = {
            "ActionClient": Client,
            "FollowPath": SimpleNamespace(Goal=SimpleNamespace),
            "Cancelled": type("Cancelled", (Exception,), {}),
            "time": SimpleNamespace(monotonic=lambda: state.clock),
            "rclpy": SimpleNamespace(spin_once=spin_once),
        }
        exec(compile(module, str(source), "exec"), namespace)
        node = namespace["Qualification"]()
        node.directory, node.owner_lost = directory, False
        node.pose, node.command, node.command_at = [0, 0, 0], [0, 0], None
        node.feedback = lambda _: None
        node.events = []
        node.record = lambda kind, detail: node.events.append(
            {"type": kind, "detail": detail}
        )
        return node, state, namespace["Cancelled"]

    def test_user_cancel_during_acceptance_drains_reply_and_cancels_exact_handle(self):
        with tempfile.TemporaryDirectory() as temporary:
            node, state, _ = self.prepare(Path(temporary))
            result = node.follow("controlled path")
            self.assertEqual(result["status"], 5)
            self.assertEqual(result["cancellation"], "user")
            self.assertEqual(state.cancellations, 1)
            self.assertTrue(state.destroyed)
            self.assertEqual(
                [e["type"] for e in node.events],
                [
                    "controller_accepted",
                    "action_cancel_response",
                    "controller_result",
                    "post_action_command",
                ],
            )
            self.assertEqual(
                node.events[0]["detail"]["goal_uuid"], bytes(range(16)).hex()
            )
            self.assertIsNone(node.active_action)

    def test_owner_loss_during_acceptance_collects_terminal_action(self):
        with tempfile.TemporaryDirectory() as temporary:
            node, state, _ = self.prepare(Path(temporary), "owner_lost")
            result = node.follow("controlled path")
            self.assertEqual(
                (result["status"], result["cancellation"]), (5, "owner_lost")
            )
            self.assertEqual(state.cancellations, 1)
            self.assertTrue(state.destroyed)

    def test_cancel_before_dispatch_never_sends_a_goal(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            node, state, cancelled = self.prepare(directory)
            (directory / "cancel").write_text("requested")
            with self.assertRaises(cancelled):
                node.follow("controlled path")
            self.assertEqual(state.dispatched, 0)

    def test_missing_acceptance_remains_bounded_and_destroys_client(self):
        with tempfile.TemporaryDirectory() as temporary:
            node, state, _ = self.prepare(Path(temporary), never_accept=True)
            with self.assertRaises(TimeoutError):
                node.follow("controlled path")
            self.assertLess(state.clock, 10.1)
            self.assertEqual(state.cancellations, 0)
            self.assertTrue(state.destroyed)
            self.assertIsNone(node.active_action)

    def test_cancel_during_server_discovery_does_not_dispatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            node, state, cancelled = self.prepare(Path(temporary), discovery="cancel")
            with self.assertRaises(cancelled):
                node.follow("controlled path")
            self.assertEqual(state.dispatched, 0)
            self.assertTrue(state.destroyed)

    def test_server_discovery_timeout_destroys_client(self):
        with tempfile.TemporaryDirectory() as temporary:
            node, state, _ = self.prepare(Path(temporary), discovery="timeout")
            with self.assertRaises(TimeoutError):
                node.follow("controlled path")
            self.assertEqual(state.dispatched, 0)
            self.assertTrue(state.destroyed)
