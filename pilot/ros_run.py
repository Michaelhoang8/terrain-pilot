"""Actual Nav2 action qualification inside the task-owned ROS 2 container."""

import argparse
import json
import math
import os
from pathlib import Path
import platform
import signal
import subprocess
import time

import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from geometry_msgs.msg import PoseStamped, TransformStamped, Twist
from lifecycle_msgs.srv import ChangeState
from nav2_msgs.action import ComputePathToPose, FollowPath
from nav_msgs.msg import OccupancyGrid, Odometry
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster
import yaml

from .contract import ROOT, canonical, digest, identity, now, request, write_json
from .geometry import MAX_DT, WATCHDOG, swept_step
from .map import Map

LOADED_IDENTITY = identity()


class Cancelled(Exception):
    pass


class Qualification(Node):
    def __init__(self, directory, value):
        super().__init__("terrain_qualification")
        self.directory, self.value = directory, value
        self.world = Map()
        self.started = time.monotonic_ns()
        self.events, self.samples, self.attempts = [], [], []
        self.pose = [*value["start"], 0.0]
        self.command = [0.0, 0.0]
        self.command_at = None
        self.last_tick = time.monotonic_ns()
        self.last_feedback = 0
        self.stall, self.tf_loss = False, False
        self.fault, self.active_action = None, None
        self.hardware_failure = None
        self.heartbeat_value = None
        self.heartbeat_seen = time.monotonic()
        self.owner_lost = False
        qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        self.map_publisher = self.create_publisher(OccupancyGrid, "/map", qos)
        self.odom_publisher = self.create_publisher(Odometry, "/odom", 10)
        self.create_subscription(Twist, "/cmd_vel", self.on_command, 10)
        self.transforms = TransformBroadcaster(self)
        self.static_transforms = StaticTransformBroadcaster(self)
        static = TransformStamped()
        static.header.frame_id, static.child_frame_id = "map", "odom"
        static.header.stamp = self.get_clock().now().to_msg()
        static.transform.rotation.w = 1.0
        self.static_transforms.sendTransform(static)
        self.create_timer(0.02, self.tick)
        message = OccupancyGrid()
        message.header.frame_id, message.header.stamp = (
            "map",
            self.get_clock().now().to_msg(),
        )
        message.info.width, message.info.height = self.world.width, self.world.height
        message.info.resolution = self.world.resolution
        message.info.origin.position.x, message.info.origin.position.y = (
            self.world.origin
        )
        message.info.origin.orientation.w = 1.0
        message.data = self.world.cells
        self.map_publisher.publish(message)
        self.record(
            "map_published",
            {
                "cells": len(message.data),
                "source_sha256": self.world.sha256,
                "qos": "reliable/transient_local/depth1",
            },
        )

    def record(self, kind, detail):
        if len(self.events) >= 16000:
            raise RuntimeError("Event budget exceeded")
        self.events.append(
            {
                "sequence": len(self.events),
                "t_ns": time.monotonic_ns() - self.started,
                "type": kind,
                "detail": detail,
            }
        )

    def on_command(self, message):
        self.command_at = time.monotonic_ns()
        self.command = [message.linear.x, message.angular.z]
        self.record(
            "cmd_vel_received",
            {
                "linear_x": message.linear.x,
                "angular_z": message.angular.z,
                "received_t_ns": self.command_at - self.started,
            },
        )

    def tick(self):
        clock = time.monotonic_ns()
        try:
            heartbeat = (self.directory / "heartbeat").read_bytes()
        except FileNotFoundError:
            heartbeat = None
        if heartbeat is not None and heartbeat != self.heartbeat_value:
            self.heartbeat_value = heartbeat
            self.heartbeat_seen = time.monotonic()
        if not self.owner_lost and time.monotonic() - self.heartbeat_seen > 3:
            self.owner_lost = True
            self.record("owner_heartbeat_expired", {"timeout_s": 3.0})
        elapsed = (clock - self.last_tick) / 1e9
        self.last_tick = clock
        dt = min(elapsed, MAX_DT)
        age = None if self.command_at is None else (clock - self.command_at) / 1e9
        effective = (
            list(self.command) if age is not None and age < WATCHDOG else [0.0, 0.0]
        )
        before = list(self.pose)
        if self.stall or self.owner_lost:
            effective = [0.0, 0.0]
        try:
            after, accepted, clearance, slack = swept_step(
                self.world, before, effective, dt
            )
        except ValueError as error:
            self.hardware_failure = str(error)
            effective = [0.0, 0.0]
            after, accepted, clearance, slack = (
                before,
                False,
                self.world.clearance(*before[:2]),
                0.0,
            )
        self.pose = after
        if not accepted and not self.hardware_failure:
            self.hardware_failure = "Swept footprint guard rejected movement"
        stamp = self.get_clock().now().to_msg()
        if not self.tf_loss:
            transform = TransformStamped()
            transform.header.frame_id, transform.child_frame_id = "odom", "base_link"
            transform.header.stamp = stamp
            transform.transform.translation.x, transform.transform.translation.y = (
                self.pose[:2]
            )
            transform.transform.rotation.z = math.sin(self.pose[2] / 2)
            transform.transform.rotation.w = math.cos(self.pose[2] / 2)
            self.transforms.sendTransform(transform)
            odom = Odometry()
            odom.header, odom.child_frame_id = transform.header, "base_link"
            odom.pose.pose.position.x, odom.pose.pose.position.y = self.pose[:2]
            odom.pose.pose.orientation = transform.transform.rotation
            odom.twist.twist.linear.x, odom.twist.twist.angular.z = effective
            self.odom_publisher.publish(odom)
        self.samples.append(
            {
                "t_ns": clock - self.started,
                "elapsed_s": elapsed,
                "dt_s": dt,
                "command_age_s": age,
                "command": list(self.command),
                "applied": effective,
                "before": before,
                "pose": after,
                "stall": self.stall,
                "owner_lost": self.owner_lost,
                "tf_published": not self.tf_loss,
                "sweep_accepted": accepted,
                "sample_clearance_m": clearance,
                "arc_sampling_slack_m": slack,
            }
        )
        if len(self.samples) > 9000:
            raise RuntimeError("Plant sample budget exceeded")

    def check_cancel(self):
        if self.owner_lost:
            raise Cancelled("Execution owner heartbeat expired")
        if (self.directory / "cancel").exists():
            raise Cancelled("Cancellation requested by local workbench")

    def spin(self, seconds, check_cancel=True):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if check_cancel:
                self.check_cancel()
            rclpy.spin_once(self, timeout_sec=0.02)

    def wait(self, future, seconds=10, check_cancel=True):
        deadline = time.monotonic() + seconds
        while not future.done():
            if time.monotonic() > deadline:
                raise TimeoutError("ROS future exceeded its bounded deadline")
            self.spin(0.02, check_cancel)
        return future.result()

    def lifecycle(self, name, transition):
        client = self.create_client(ChangeState, f"/{name}_server/change_state")
        if not client.wait_for_service(timeout_sec=8):
            raise TimeoutError(f"Lifecycle service missing: {name}")
        change = ChangeState.Request()
        change.transition.id = transition
        response = self.wait(client.call_async(change))
        self.record(
            "lifecycle_transition",
            {"server": name, "transition_id": transition, "success": response.success},
        )
        if not response.success:
            raise RuntimeError("Lifecycle transition rejected")
        self.destroy_client(client)
        self.spin(0.4)

    def pose_message(self, point):
        result = PoseStamped()
        result.header.frame_id, result.header.stamp = (
            "map",
            self.get_clock().now().to_msg(),
        )
        result.pose.position.x, result.pose.position.y = point
        result.pose.orientation.w = 1.0
        return result

    def plan(self, goal):
        client = ActionClient(self, ComputePathToPose, "/compute_path_to_pose")
        if not client.wait_for_server(timeout_sec=5):
            raise TimeoutError("Planner action not available")
        message = ComputePathToPose.Goal()
        message.start, message.goal = (
            self.pose_message(self.pose[:2]),
            self.pose_message(goal),
        )
        message.use_start, message.planner_id = True, self.value["planner"]
        self.record(
            "planner_request",
            {"start": self.pose[:2], "goal": goal, "planner": message.planner_id},
        )
        handle = self.wait(client.send_goal_async(message))
        if not handle.accepted:
            raise RuntimeError("Planner rejected the action goal")
        result = self.wait(handle.get_result_async())
        path = result.result.path
        detail = {
            "status": result.status,
            "error_code": result.result.error_code,
            "planning_time_ns": result.result.planning_time.sec * 1000000000
            + result.result.planning_time.nanosec,
            "path": [[p.pose.position.x, p.pose.position.y] for p in path.poses],
        }
        self.record("planner_result", detail)
        client.destroy()
        return path, detail

    def feedback(self, message):
        clock = time.monotonic_ns()
        if clock - self.last_feedback >= 100000000:
            self.last_feedback = clock
            self.record(
                "controller_feedback",
                {
                    "distance_to_goal": message.feedback.distance_to_goal,
                    "speed": message.feedback.speed,
                },
            )

    def cancel_action(self, handle, reason):
        response = self.wait(handle.cancel_goal_async(), 5, False)
        self.record(
            "action_cancel_response",
            {
                "reason": reason,
                "return_code": response.return_code,
                "goals_canceling": len(response.goals_canceling),
            },
        )

    def follow(self, path, fault=None):
        # Cancellation before dispatch must not create a new remote action.
        self.check_cancel()
        client = ActionClient(self, FollowPath, "/follow_path")
        try:
            if not client.wait_for_server(timeout_sec=5):
                raise TimeoutError("Controller action not available")
            message = FollowPath.Goal()
            message.path, message.controller_id = path, "FollowPath"
            message.goal_checker_id, message.progress_checker_id = (
                "goal_checker",
                "progress_checker",
            )
            self.check_cancel()
            # Once sent, the server can already be moving while the acceptance
            # reply is in flight. Keep spinning until the bounded reply arrives;
            # then cancel the actual handle and collect its terminal result.
            handle = self.wait(
                client.send_goal_async(message, feedback_callback=self.feedback),
                check_cancel=False,
            )
            if not handle.accepted:
                raise RuntimeError("Controller rejected the action goal")
            self.active_action = handle
            self.record(
                "controller_accepted",
                {"goal_uuid": bytes(handle.goal_id.uuid).hex(), "fault": fault},
            )
            result = handle.get_result_async()
            begun = time.monotonic()
            injected = False
            cancellation = None
            while not result.done():
                age = time.monotonic() - begun
                if self.owner_lost and cancellation is None:
                    cancellation = "owner_lost"
                    self.cancel_action(handle, cancellation)
                if (self.directory / "cancel").exists() and cancellation is None:
                    cancellation = "user"
                    self.cancel_action(handle, cancellation)
                if age > 55 and cancellation is None:
                    cancellation = "supervisor_timeout"
                    self.cancel_action(handle, cancellation)
                if fault and not injected and age >= 0.8:
                    injected = True
                    self.record("fault_injected", {"kind": fault})
                    if fault == "stall":
                        self.stall = True
                    elif fault == "tf-loss":
                        self.tf_loss = True
                    elif fault in ("cancel", "deadline"):
                        cancellation = fault
                        self.cancel_action(handle, fault)
                if cancellation and age > 62:
                    raise TimeoutError(
                        "Controller did not terminate after cancellation"
                    )
                self.spin(0.02, False)
            final = result.result()
            detail = {
                "status": final.status,
                "error_code": final.result.error_code,
                "cancellation": cancellation,
                "final_pose": list(self.pose),
                "elapsed_s": time.monotonic() - begun,
            }
            self.record("controller_result", detail)
            self.spin(0.4, False)
            self.record(
                "post_action_command",
                {
                    "command": list(self.command),
                    "command_age_s": None
                    if self.command_at is None
                    else (time.monotonic_ns() - self.command_at) / 1e9,
                },
            )
            return detail
        finally:
            self.active_action = None
            client.destroy()


def run(directory):
    admitted = json.loads((directory / "request.json").read_text(encoding="utf-8"))
    value = request(admitted["request"])
    method = identity()
    if admitted["implementation"] != method or method != LOADED_IDENTITY:
        raise ValueError("Method differs from admitted request")
    config = yaml.safe_load((ROOT / "container/nav2.yaml").read_text(encoding="utf-8"))
    if value["scenario"] == "progress-timeout":
        config["controller_server"]["ros__parameters"]["progress_checker"][
            "movement_time_allowance"
        ] = 1.0
    parameters = directory / "effective-parameters.yaml"
    parameters.write_text(yaml.safe_dump(config), encoding="utf-8")
    servers, logs = [], []
    started = now()
    rclpy.init()
    node = Qualification(directory, value)
    if node.world.sha256 != admitted["source_sha256"]:
        raise ValueError("Source differs from admitted request")
    if node.world.clearance(*value["start"]) < 0.2:
        raise ValueError("Start footprint lacks required 0.2m clearance")
    outcome, error = "failed", None
    try:
        for name in ("planner", "controller"):
            log = (directory / f"{name}.log").open("w", encoding="utf-8")
            logs.append(log)
            process = subprocess.Popen(
                [
                    f"/opt/ros/jazzy/lib/nav2_{name}/{name}_server",
                    "--ros-args",
                    "--params-file",
                    str(parameters),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            servers.append(process)
            node.record("server_started", {"server": name, "pid": process.pid})
        node.spin(1.5)
        for name in ("planner", "controller"):
            for transition in (1, 3):
                node.lifecycle(name, transition)
        node.record(
            "graph_observed",
            {
                "nodes": sorted(node.get_node_names()),
                "topics": node.get_topic_names_and_types(),
            },
        )
        target = value["goal"]
        path, plan = node.plan(target)
        if plan["status"] != 4 or not path.poses:
            outcome = "planning_failed"
        else:
            fault = (
                "stall"
                if value["scenario"] == "stall-recovery"
                else value["scenario"]
                if value["scenario"] in ("tf-loss", "cancel", "deadline")
                else None
            )
            result = node.follow(path, fault)
            node.attempts.append({"planner": plan, "controller": result})
            if (
                value["scenario"] == "stall-recovery"
                and result["status"] == 6
                and result["cancellation"] is None
            ):
                node.stall = False
                node.command = [0.0, 0.0]
                node.record(
                    "recovery_started",
                    {
                        "operation": "Remove authored actuator stall; request a new path and a new controller action"
                    },
                )
                node.spin(0.4)
                path, plan = node.plan(value["goal"])
                if plan["status"] == 4 and path.poses:
                    result = node.follow(path)
                    node.attempts.append({"planner": plan, "controller": result})
            outcome = (
                "succeeded"
                if result["status"] == 4
                else "cancelled"
                if result["status"] == 5
                else "controller_failed"
            )
            if result["cancellation"] in ("deadline", "supervisor_timeout"):
                outcome = "timed_out"
            elif result["cancellation"] == "owner_lost":
                outcome = "interrupted"
    except Cancelled as failure:
        outcome, error = "interrupted" if node.owner_lost else "cancelled", str(failure)
    except Exception as failure:
        outcome, error = "failed", f"{type(failure).__name__}: {failure}"
    finally:
        for process in servers:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
        for process in servers:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=3)
            node.record(
                "server_reaped", {"pid": process.pid, "exit_code": process.returncode}
            )
        for log in logs:
            log.close()
    if identity() != method or Map().sha256 != admitted["source_sha256"]:
        raise ValueError(
            "Source or implementation changed during execution; result withheld"
        )
    events = b"".join(canonical(event) + b"\n" for event in node.events)
    (directory / "events.jsonl").write_bytes(events)
    packages = Path("/opt/terrain-packages.tsv").read_text()
    report = {
        "schema": "terrain-run/v1",
        "run_id": admitted["run_id"],
        "request": value,
        "started_utc": started,
        "finished_utc": now(),
        "outcome": outcome,
        "error": error,
        "source_sha256": node.world.sha256,
        "implementation": method,
        "execution_image_id": admitted["image_id"],
        "effective_parameters_sha256": digest(parameters.read_bytes()),
        "provider": {
            "ros": "Jazzy",
            "middleware": os.environ.get("RMW_IMPLEMENTATION"),
            "system": platform.platform(),
            "packages": [
                line
                for line in packages.splitlines()
                if line.startswith(
                    ("ros-jazzy-nav2-", "ros-jazzy-rclpy", "ros-jazzy-rmw-fastrtps")
                )
            ],
        },
        "events": {"count": len(node.events), "sha256": digest(events)},
        "attempts": node.attempts,
        "samples": node.samples,
        "plant_failure": node.hardware_failure,
        "final_pose": node.pose,
        "goal_error_m": math.dist(node.pose[:2], value["goal"]),
        "limits": "Author-created ideal circular differential-drive simulation with perfect odometry. Actual ROS2/Nav2 actions, no physical robot, perception, SLAM or safety certification. Timing is observed host wall-clock execution, not a real-time guarantee.",
    }
    node.destroy_node()
    rclpy.shutdown()
    write_json(directory / "report.json", report)
    print(
        json.dumps(
            {
                "outcome": outcome,
                "samples": len(report["samples"]),
                "goal_error_m": report["goal_error_m"],
                "error": error,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/output"))
    run(parser.parse_args().output)
