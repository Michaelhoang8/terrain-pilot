# Architecture and protocol

The browser reads a local HTTP API and never creates ROS messages directly. SQLite admits a request keyed by its exact scenario, planner, start, goal, source and implementation identity. One host worker owns the ledger; a second local OS lock permits only one ROS container across project workspaces. These file locks are local coordination, not distributed consensus.

```text
HTTP request → queued ledger → running/immutable source bundle
  → isolated ROS container → lifecycle configure/activate
  → ComputePathToPose → FollowPath → terminal action
  → both native servers reaped → container stopped/removed
  → independent numerical oracle → atomic report publication
```

The method inventory binds ROS configuration, plant/map code, host worker/store/ownership, bounded Docker control, runner, numerical gate and Dockerfile. Loaded-process snapshots reject disk changes before admission and publication. The runner copies the exact admitted method bytes into a read-only whitelist bundle, along with verified publisher assets. UI/CSS and browser test source are outside the numerical method inventory and have separate evidence hashes.

POSIX launches explicitly pass the host UID:GID to Docker. Output ownership therefore follows the directory's actual owner; the container does not gain capabilities to bypass it. Windows launches retain Docker Desktop's bind-mount behavior. New runs always bind the loaded current method. Review of historical receipts may resolve a complete hash-bound source snapshot; that path does not authorize a new run with obsolete code.

## Plant and geometry

The publisher PGM is 384×384, resolution 0.05 m, origin (-10,-10,0). Top-to-bottom raster rows are flipped into ROS bottom-to-top cells. Occupancy follows the original negate/free/occupied thresholds. Unknown cells and map boundaries are blocked.

The simulated circular robot has radius 0.12 m. Its pose follows the exact constant-command unicycle arc, evaluated with midpoint/sinc displacement to avoid subtractive cancellation near zero angular velocity. The observed timer interval is capped at 0.1 s; a command older than 0.3 s applies zero velocity. Inputs are bounded to |v|≤0.5 m/s and |ω|≤2 rad/s. The integration/collision guard samples the arc at at most 5 mm spacing, computes exact distance to blocked-cell rectangles, and adds half the arc spacing as a Lipschitz clearance bound. These conservative checks concern the authored circle on a static grid; they do not model tracking error, sensor uncertainty, body articulation or physical acceleration.

RPP uses a 0.4 m/s desired speed and 20 Hz controller. The plant timer is nominally 50 Hz, but recorded intervals are actual host monotonic observations. No hard-real-time claim is made. Nav2's configured costmap inflation is a separate planner/controller mechanism, not the independent geometry oracle.

## State and failure boundaries

Queued cancellation becomes terminal without launching. Running cancellation records a revisioned intent and a local cancel marker; the ROS client requests actual action cancellation. A terminal **completed ledger receipt** can describe succeeded, cancelled, timed-out or failed navigation. It means evidence was verified, not that the robot reached its goal.

The controller client checks cancellation before discovery and immediately before dispatch. After dispatch, a bounded acceptance wait continues spinning even when cancellation arrives: the server may already be executing while its reply is in flight. Once the handle arrives, cancellation goes through that handle and its terminal result is collected. Discovery/acceptance failure destroys the client; the enclosing run still owns native server cleanup. A client-side interrupted wait alone is not a CancelGoal receipt.

A cancellation racing successful publication wins: no success report is exposed. Restart marks unfinished active jobs interrupted and preserves queued requests and completed receipts. A retained stage without an atomic published digest cannot be exported. Same-key retries bind identical inputs; changed-content retries conflict.

Every Docker control call has a 15-second limit. The container runner has a 150-second execution budget; the parent has a 210-second total runner budget and an exact-label cleanup fallback. Native child stdin is disconnected from the liveness pipe. On owner loss, a changing heartbeat expires after three seconds, applies zero motion, cancels the active action and reaps both native servers. Cleanup failure is recorded as unconfirmed rather than represented as success.

## Evidence

Each immutable report contains the admitted request/method/source, actual image ID and package versions, effective parameter digest, ordered event digest, action UUIDs/results and every accepted plant sample. Events use a monotonically ordered sequence with monotonic nanosecond timestamps; UTC run boundaries are separate. The independent oracle binds the latest received velocity to each sample, reconstructs the arc via Simpson quadrature, recomputes rectangle clearance and verifies action/result/cleanup identity.

The interface's timeline replays those observations. It does not issue commands or interpolate a fabricated control stream. Full paths from all recovery attempts are visible; the motion trace is limited to the selected recorded sample. Stale asynchronous selections cannot re-enable exports or replace a newer selection.
