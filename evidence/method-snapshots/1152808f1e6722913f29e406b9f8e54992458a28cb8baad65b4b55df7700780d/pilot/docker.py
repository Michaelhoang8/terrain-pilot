"""Bounded Docker control calls and exact ownership-checked container cleanup."""

import json
import subprocess


def call(arguments, timeout=15, check=True):
    return subprocess.run(
        ["docker", *arguments],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=check,
    )


def inspect_owned(run_id):
    name = "terrain-pilot-" + run_id
    result = call(["inspect", name], check=False)
    if result.returncode:
        # A missing container is an expected state before successful creation.
        # Other daemon failures remain failures rather than proving absence.
        if "no such" in result.stderr.lower():
            return None
        raise RuntimeError("Owned container inspection failed: " + result.stderr[:300])
    metadata = json.loads(result.stdout)[0]
    labels = metadata["Config"].get("Labels", {})
    if (
        labels.get("io.terrain-pilot.owner") != "terrain-pilot"
        or labels.get("io.terrain-pilot.run") != run_id
    ):
        raise ValueError("Refusing to operate on a container with mismatched ownership")
    return metadata


def stop_owned(run_id):
    metadata = inspect_owned(run_id)
    if metadata is not None and metadata["State"]["Running"]:
        call(["stop", "--time", "5", "terrain-pilot-" + run_id], timeout=15)
        metadata = inspect_owned(run_id)
        if metadata is None or metadata["State"]["Running"]:
            raise RuntimeError("Owned container stop could not be confirmed")
    return metadata


def reap(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
