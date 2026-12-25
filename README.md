# Terrain Pilot

A ROS 2 navigation qualification workbench. Actual Nav2 planner and controller processes exchange actions, transforms, odometry and velocity commands with an authored, bounded differential-drive simulation. The map comes from the Nav2 project; recorded execution evidence drives the map and timeline.

## What runs

- NavFn A* and Dijkstra plugins provide real `ComputePathToPose` results.
- Regulated Pure Pursuit executes real `FollowPath` actions. The authored plant publishes `/map`, `/odom`, `map → odom → base_link` transforms and receives `/cmd_vel`.
- A serial executor admits at most two jobs, pins source and implementation bytes, and publishes a terminal report only after native cleanup and independent numerical reconciliation.
- The workbench compares planned paths, replays measured pose/velocity samples, inspects lifecycle/action events and exports the exact retained evidence.

**Simulation boundary:** motion is an authored ideal circular unicycle with perfect odometry. The publisher map is a simulation fixture, not real robot recordings. No perception, SLAM, physics simulator, physical robot, remote robot connection, real-time guarantee or safety certification is claimed.

## Run locally

Python 3.12+ and Node 22+ support the review/tests. Docker Desktop or Docker Engine is required only to execute new ROS cases; retained studies can be inspected without Docker.

```sh
python -m venv .venv
# Activate .venv for your shell.
python -m pip install -r requirements-lock.txt
python run.py --port 8919
```

Open `http://127.0.0.1:8919/`. The original weighted-grid planner remains available at `/legacy`, with its algorithm and tests preserved. [Legacy documentation](docs/LEGACY.md) describes its different discrete footprint model.

Before submitting a new ROS run:

```sh
docker build -f container/Dockerfile -t terrain-pilot-ros:jazzy-v1 .
```

The Dockerfile pins the official ROS base digest and the Nav2 release, 1.3.14. The ROS package index rebuilds each release every few weeks and removes the older build, so the build date is left open; every run records the exact builds it used. If the release itself is no longer offered, the build fails rather than moving to a newer one.

Each run owns one container: **2 CPU, 768 MiB RAM/swap cap, 192 PIDs, no network, no published ports, read-only root/source**, with only its output directory writable. No existing Docker networks, volumes, contexts, devices or robot addresses are used.

On Linux, the container runs as the invoking user's UID:GID so it can write the owned output directory without added capabilities or relaxed permissions. The optional isolated ownership proof uses its own short-lived tmpfs volume; normal runs use only the two stated bind mounts.

## Qualification

Eight real cases cover both nominal planners, a one-second progress allowance, actuator stall followed by a fresh plan/action, TF/odometry withholding, action cancellation, supervisor deadline and blocked goal. The TF-loss case actually produced a progress-checker abort (`105`); it is not labeled a transform-specific error. Recovery removes the authored stall and starts new actions; it is not an untested Nav2 behavior-tree recovery claim.

[Qualification results](evidence/qualification.json) bind each case to its source, image, parameters and method. [Lifecycle evidence](evidence/lifecycle.json) records real HTTP cancellation, hard owner termination, parent-pipe/heartbeat recovery and restart publication rules. [Corruption checks](evidence/corruption.json) reject 14 altered receipts, including impossible motion that passes structural checks alone. The retained qualification contains 4,738 plant samples; the three browser-created runs add independently reconciled successful/cancelled executions. The local suites pass 36 Python and 15 Node tests.

The first hosted Linux native run exposed an output-directory ownership error before ROS started. [CI diagnosis and follow-up](docs/CI.md) preserves that failure and distinguishes the new non-root native proof from the eight earlier Windows-hosted qualification runs. Their reports, catalog and screenshots retain the original method identity; an exact source snapshot makes them independently verifiable after the launcher fix.

The next hosted run passed all eight scenarios and exposed a separate cancellation race while a controller goal's acceptance reply was pending. The current implementation drains that bounded reply, cancels the actual handle and collects terminal action evidence. [Current lifecycle verification](evidence/acceptance-lifecycle/verification.json) retains fresh real user-cancel and hard-owner-loss checks; six controlled method tests cover the exact asynchronous boundaries.

```sh
python -m unittest discover -s tests -v
node --test
npm run check
python scripts/verify_reference.py studies/qualified/nominal-astar
# New isolated executions; choose an empty output directory.
python scripts/qualify.py --output runtime/new-qualification
python scripts/verify_lifecycle.py --output runtime/new-lifecycle
```

The independent oracle imports no application helpers. It decodes the original PGM with Pillow, uses NumPy rectangle distances, integrates motion with Simpson quadrature, and binds applied commands to recorded receipt times. It does not reimplement NavFn or validate a physical robot. Timing is a single observed host execution per case, not a benchmark distribution.

Cross-platform core checks and an actual Linux ROS/browser workflow are authored in [CI](.github/workflows/test.yml). Hosted execution status and recordings are reported only after a completed run; local tests are not described as hosted results.

## Running workbench

The [latest hosted run](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/51694702117) repeated all eight cases on the December 15 builds of Nav2 1.3.14. Every case ended the same way as before, and all 14 altered receipts were rejected. [Run summary](evidence/ci/51694702117/run.json).

The [hosted run 46342895770](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/46342895770) passed all five jobs, including actual ROS navigation, cancellation, owner loss, and Chromium interaction. Watch the [original hosted recording](evidence/ci/46342895770/actual-navigation-evidence/evidence/ci-browser/video/c9c924061e4a1a861a81f16b237265a2.webm) or its [MP4 copy](evidence/ci/46342895770/browser-workflow.mp4). The copy retains all 616 frames and presentation times; [conversion verification](evidence/ci/46342895770/video-conversion.json) records both full decode checks. [Hosted evidence and failure history](docs/CI.md) separate this successful run from the earlier corrections.

All eleven images are actual application screenshots. [Browser workflow and capture chronology](evidence/browser-session.json), [download/SQLite reconciliation](evidence/browser-export-verification.json) and the [image manifest](docs/screenshots/manifest.json) distinguish observed UI actions from numerical verification. The eight earlier desktop views precede small presentation corrections; the final mobile, legacy and cancellation-feedback views follow them.

Retained NavFn A* result: 1,057 recorded samples over 21.15 seconds on the original Nav2 simulation map.

![Retained NavFn A* result: 1,057 recorded samples over 21.15 seconds on the original Nav2 simulation map.](docs/screenshots/overview.jpg)

The retained A* execution with the alternative NavFn Dijkstra plan overlaid; planned paths and recorded motion remain distinct.

![The retained A* execution with the alternative NavFn Dijkstra plan overlaid; planned paths and recorded motion remain distinct.](docs/screenshots/comparison.jpg)

Actual configuration drawer with Nominal and Dijkstra selected before the browser-created execution.

![Actual configuration drawer with Nominal and Dijkstra selected before the browser-created execution.](docs/screenshots/configure.jpg)

Source inspector for the browser-created Dijkstra run, including exact map, method, provider image and UTC identities.

![Source inspector for the browser-created Dijkstra run, including exact map, method, provider image and UTC identities.](docs/screenshots/source.jpg)

The browser-created Dijkstra run succeeded with 975 samples over 19.51 seconds; its downloaded evidence is independently reconciled.

![The browser-created Dijkstra run succeeded with 975 samples over 19.51 seconds; its downloaded evidence is independently reconciled.](docs/screenshots/browser-run.jpg)

Observed stall/recovery: first action aborts with progress error 105; a new plan and second action succeed after the authored stall is removed.

![Observed stall/recovery: first action aborts with progress error 105; a new plan and second action succeed after the authored stall is removed.](docs/screenshots/recovery.jpg)

The TF-loss event selected at 4.47 seconds (sample 224 of 451), showing withheld transforms/odometry and the observed progress abort.

![The TF-loss event selected at 4.47 seconds (sample 224 of 451), showing withheld transforms/odometry and the observed progress abort.](docs/screenshots/tf-loss.jpg)

First actual browser cancellation: 740 samples, 317 evidence events, action status 5 and 1.592 m remaining goal distance.

![First actual browser cancellation: 740 samples, 317 evidence events, action status 5 and 1.592 m remaining goal distance.](docs/screenshots/cancellation.jpg)

390 by 844 requested viewport, 375 px document without overflow; the browser-created Dijkstra result is identified by its Local short ID.

![390 by 844 requested viewport, 375 px document without overflow; the browser-created Dijkstra result is identified by its Local short ID.](docs/screenshots/mobile.jpg)

Original grid planner in its dark custom-font view: Slow terrain, Dijkstra, 1 by 1 footprint and diagonal moves; 268 expansions, 21 moves, cost 24.728.

![Original grid planner in its dark custom-font view: Slow terrain, Dijkstra, 1 by 1 footprint and diagonal moves; 268 expansions, 21 moves, cost 24.728.](docs/screenshots/legacy.jpg)

Second actual browser cancellation with the configuration drawer left open: terminal feedback confirms verified cancelled evidence.

![Second actual browser cancellation with the configuration drawer left open: terminal feedback confirms verified cancelled evidence.](docs/screenshots/cancellation-feedback.jpg)

## Engineering notes

[Architecture and protocol](docs/ARCHITECTURE.md) · [Runbook](docs/RUNBOOK.md) · [Threat model](docs/THREAT-MODEL.md) · [Source provenance](docs/PROVENANCE.md)

Original code is MIT licensed. Nav2 source assets retain their publisher Apache 2.0 terms; Michroma and Mona Sans retain their SIL Open Font Licenses. See [third-party attribution](THIRD_PARTY.md).
