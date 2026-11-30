"""Run one isolated, resource-bounded real ROS 2/Nav2 qualification case."""

import argparse
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
import threading
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot.contract import identity, request, write_json, digest
from pilot.map import Map
from pilot.ownership import OwnerLock
from pilot import docker

IMAGE = "terrain-pilot-ros:jazzy-v1"
LOADED_IDENTITY = identity()


def container_command(run_id, bundle, output, image):
    # Match Linux bind-directory ownership without adding capabilities or chmod.
    # Windows Docker mounts do not expose a POSIX host UID/GID.
    user = ["--user", f"{os.getuid()}:{os.getgid()}"] if os.name == "posix" else []
    return [
        "docker",
        "run",
        "--name",
        "terrain-pilot-" + run_id,
        "--label",
        "io.terrain-pilot.owner=terrain-pilot",
        "--label",
        f"io.terrain-pilot.run={run_id}",
        "--cpus",
        "2",
        "--memory",
        "768m",
        "--memory-swap",
        "768m",
        "--pids-limit",
        "192",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--tmpfs",
        "/tmp:rw,size=64m",
        *user,
        "--mount",
        f"type=bind,src={bundle},dst=/app,readonly",
        "--mount",
        f"type=bind,src={output},dst=/output",
        image,
        "python3",
        "-m",
        "pilot.ros_run",
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="nominal")
    parser.add_argument("--planner", default="AStar")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--watch-parent", action="store_true")
    parser.add_argument("--admitted", action="store_true")
    args = parser.parse_args()
    method = LOADED_IDENTITY
    if identity() != method:
        raise ValueError("Loaded runner differs from current source; restart")
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()) and not args.admitted:
        raise ValueError(
            "Choose an empty result directory; published results are not overwritten"
        )
    output.mkdir(parents=True, exist_ok=True)
    value = request(
        {
            "scenario": args.scenario,
            "planner": args.planner,
            "start": [-1.5, -1.5],
            "goal": [0.0, -1.0] if args.scenario == "blocked-goal" else [1.5, 1.5],
        }
    )
    metadata = json.loads(docker.call(["image", "inspect", IMAGE]).stdout)[0]
    if (
        metadata["Config"].get("Labels", {}).get("io.terrain-pilot.image")
        != "jazzy-nav2-1.3.14"
    ):
        raise ValueError("Unexpected image; build the pinned container/Dockerfile")
    run_id = str(uuid.uuid4())
    if args.admitted:
        admitted = json.loads((output / "request.json").read_text(encoding="utf-8"))
        run_id, value = str(uuid.UUID(admitted["run_id"])), request(admitted["request"])
        if (
            admitted["implementation"] != method
            or admitted["source_sha256"] != Map().sha256
        ):
            raise ValueError("Admitted source or method differs from current worker")
    bundle = ROOT / ".runtime/bundles" / run_id
    bundle.mkdir(parents=True, exist_ok=False)
    for folder in ("pilot", "sources/nav2"):
        destination = bundle / folder
        destination.mkdir(parents=True)
        for source in (ROOT / folder).iterdir():
            if source.is_file() and (folder != "pilot" or source.suffix == ".py"):
                shutil.copyfile(source, destination / source.name)
    for name, expected in method["files"].items():
        raw = (ROOT / name).read_bytes()
        if digest(raw.replace(b"\r\n", b"\n")) != expected:
            raise ValueError("Method changed while preparing isolated source bundle")
        destination = bundle / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw)
    write_json(
        output / "request.json",
        {
            "run_id": run_id,
            "request": value,
            "implementation": method,
            "source_sha256": Map().sha256,
            "image_id": metadata["Id"],
        },
    )
    parent_lost = threading.Event()
    if args.watch_parent:

        def watch():
            os.read(sys.stdin.fileno(), 1)
            parent_lost.set()

        threading.Thread(target=watch, daemon=True).start()
    (output / "heartbeat").write_text("0", encoding="ascii")
    command = container_command(run_id, bundle, output, metadata["Id"])
    begun = time.monotonic()
    with (output / "runner.log").open("w", encoding="utf-8") as log:
        # The Docker CLI must not inherit the parent's liveness pipe. The
        # supervisor alone reads it; native execution receives no interactive input.
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT
        )
        try:
            heartbeat = 0
            while process.poll() is None:
                if time.monotonic() - begun > 150:
                    raise TimeoutError(
                        "Owned container exceeded total 150-second budget"
                    )
                if not parent_lost.is_set():
                    heartbeat += 1
                    # This is only a changing liveness token, never a report/input.
                    # In-place bytes avoid Windows bind-mount rename sharing locks.
                    (output / "heartbeat").write_text(str(heartbeat), encoding="ascii")
                time.sleep(0.2)
        finally:
            try:
                owned = docker.stop_owned(run_id)
                if owned is not None:
                    write_json(
                        output / "container.json",
                        {
                            "image_id": owned["Image"],
                            "execution_user": owned["Config"].get("User", ""),
                            "limits": {
                                "memory": owned["HostConfig"]["Memory"],
                                "memory_swap": owned["HostConfig"]["MemorySwap"],
                                "nano_cpus": owned["HostConfig"]["NanoCpus"],
                                "network": owned["HostConfig"]["NetworkMode"],
                                "read_only": owned["HostConfig"]["ReadonlyRootfs"],
                                "pids": owned["HostConfig"]["PidsLimit"],
                            },
                            "state": owned["State"],
                            "elapsed_s": time.monotonic() - begun,
                        },
                    )
                    docker.call(["rm", "terrain-pilot-" + run_id])
            finally:
                docker.reap(process)
    if process.returncode != 0:
        raise RuntimeError(
            f"Owned ROS process exited {process.returncode}; inspect runner.log"
        )
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    if identity() != method:
        raise ValueError("Host implementation changed during execution")
    print(
        json.dumps(
            {
                "run_id": run_id,
                "outcome": report["outcome"],
                "samples": len(report["samples"]),
                "goal_error_m": report["goal_error_m"],
            }
        )
    )


if __name__ == "__main__":
    with OwnerLock(ROOT / "runtime/ros-execution.lock"):
        main()
