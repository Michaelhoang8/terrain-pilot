# Interview guide

“I built a navigation qualification workbench around actual ROS 2 and Nav2. The planner and controller are real middleware processes, while the motion plant is a small authored simulation with perfect odometry. That let me test action lifecycle, cancellation, failures and evidence handling without pretending I had a physical robot.”

## Explain the work

Start with the map and timeline. Select the stall/recovery case: a real FollowPath action aborts with progress error 105, the authored stall is removed, and new planner/controller actions complete. Show the ordered event records and exact goal error. The important result is the state transition and verified evidence, not a claimed universal speedup.

Explain that A* and Dijkstra are actual NavFn plugins. The old browser grid algorithms remain separately testable against Bellman–Ford; their discrete weighted/square-footprint model is different from the ROS configuration.

“I did not trust an attractive path drawing. A second implementation decodes the publisher PGM, reconstructs each motion step with numerical quadrature and checks distance to obstacle rectangles. It binds recorded commands, sample times and action results. Corrupted poses can pass JSON and digest-wrapper checks, so the independent numerical gate is part of publication.”

## Useful debugging story

Direct CLI runs worked, but the first real HTTP lifecycle test stalled before container creation on Windows. The Docker child inherited a pipe being used for owner-liveness monitoring. I disconnected native stdin, used the actual Python interpreter rather than a virtualenv redirector for the owned supervisor, bounded every Docker control call and added a parent deadline. Tests execute blocked child processes, and a real hard-owner-loss drill verifies that heartbeat expiry cancels the action and restart does not expose an unpublished stage.

A peer numerical probe also caught cancellation near a 1e-9 rad/s turn: subtracting nearly equal trigonometric values caused a roughly 7e-9 m error. A midpoint/sinc formulation removes that error without loosening the oracle tolerance. Threshold-adjacent regression cases now check it explicitly.

The TF-loss case is another honest observation: withholding TF and odometry produced a progress-checker abort, not the transform-specific error one might expect. The report preserves that actual result.

## Boundaries to state clearly

No real robot, localization algorithm, SLAM, perception, hardware safety validation, production fleet deployment or real-time performance guarantee. The map is a publisher simulation asset. Recovery is an explicit new-plan/new-action sequence, not a full behavior-tree stack. Local file locks are not distributed coordination. Timing comes from observed single executions; comparisons are scoped to these inputs and provider settings.
