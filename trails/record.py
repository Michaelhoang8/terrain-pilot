"""Turn the lab's log into the files the page and the tests use.

    python -m trails.record intel.clf intel.relations

The log is CC0 from MIT's robotics data set archive. The relations are 2,984 moves
between pairs of moments, checked by hand, from the University of Freiburg's SLAM
benchmark. They are only used to keep score, so they are not copied here.
"""

import gzip
import json
import sys
from pathlib import Path

import numpy as np

from trails import slam

HERE = Path(__file__).resolve().parent


def read_log(path):
    sweeps, wheels, clock = [], [], []
    for line in Path(path).read_text(encoding="ascii", errors="replace").splitlines():
        if line.startswith("FLASER 180 "):
            part = line.split()
            sweeps.append(part[2:182])
            wheels.append(part[185:188])
            clock.append(part[188])
    return np.array(sweeps, float), np.array(wheels, float), np.array(clock, float)


def worth_keeping(wheels, move=0.25, turn=0.2):
    """A sweep each time the robot has gone 25 cm or turned about 11 degrees."""
    keep = [0]
    for i in range(1, len(wheels)):
        step = slam.between(wheels[keep[-1]], wheels[i])
        if np.hypot(step[0], step[1]) > move or abs(step[2]) > turn:
            keep.append(i)
    return np.array(keep)


def misses(poses, keep, wheels, clock, checked):
    """How far each hand-checked move is from ours, in metres and degrees."""
    last = np.searchsorted(keep, np.arange(len(clock)), side="right") - 1
    every = slam.join(poses[last], slam.between(wheels[keep[last]], wheels))
    start = np.abs(clock[None] - checked[:, :1]).argmin(1)
    end = np.abs(clock[None] - checked[:, 1:2]).argmin(1)
    off = slam.between(checked[:, [2, 3, 7]], slam.between(every[start], every[end]))
    return np.hypot(off[:, 0], off[:, 1]), np.degrees(np.abs(off[:, 2]))


def pack(sweeps):
    cm = np.where(sweeps < slam.FAR, np.rint(sweeps * 100), 0).astype("<u2")
    cm[:, 1:] -= cm[:, :-1].copy()
    return gzip.compress(cm.tobytes(), 9, mtime=0)


def load():
    """The committed trip: sweeps in metres, and everything else."""
    trip = json.loads((HERE / "trip.json").read_text(encoding="utf-8"))
    raw = np.frombuffer(gzip.decompress((HERE / "sweeps.gz").read_bytes()), "<u2")
    cm = np.cumsum(raw.reshape(-1, 180), axis=1, dtype="<u2")
    return cm / 100.0, trip


def main(log, relations):
    sweeps, wheels, clock = read_log(log)
    checked = np.loadtxt(relations)
    keep = worth_keeping(wheels)
    (HERE / "sweeps.gz").write_bytes(pack(sweeps[keep]))
    # From here on, use exactly what gets written down.
    counted = wheels[keep].round(4)
    clouds = [slam.points(s) for s in np.where(sweeps[keep] < slam.FAR, sweeps[keep].round(2), 0)]
    walls = slam.match_walls(counted, clouds)
    rooms, ties = slam.remember_rooms(walls, clouds)
    trip = {
        "sweeps": len(sweeps),
        "metres": round(float(np.hypot(*np.diff(wheels[:, :2], axis=0).T).sum())),
        "checked": len(checked),
        "clock": (clock[keep] - clock[0]).round(1).tolist(),
        "ties": [[int(a), int(b)] for a, b in ties],
        "score": {},
    }
    for name, poses in (("wheels", counted), ("walls", walls), ("rooms", rooms)):
        far, turned = misses(poses, keep, wheels, clock, checked)
        trip["score"][name] = {
            "metres": round(float(far.mean()), 4),
            "worst": round(float(far.max()), 2),
            "degrees": round(float(turned.mean()), 2),
        }
        trip[name] = poses.round(4).tolist()
    (HERE / "trip.json").write_text(json.dumps(trip, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(trip["score"])


if __name__ == "__main__":
    main(*sys.argv[1:])
