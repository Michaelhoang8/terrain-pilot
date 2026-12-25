# Runbook

1. Install the pinned Python packages, then start `python run.py --port 8919`. Browse retained results without Docker.
2. To execute, build the pinned Docker image as described in the README. Do not change your Docker context or connect a robot.
3. Use Configure run, select a bounded case/planner/start/goal, then Run qualification. Only two local jobs can be admitted at a time; one executes.
4. Inspect the terminal report. A completed receipt may contain a navigation failure; read its outcome and action status. Scrub the map/timeline, inspect Events/Source and download Evidence JSON.
5. Cancel from Configure run while the selected job is queued/running. Revision conflicts require refreshing the observed state. Cancellation does not delete evidence.

## Reproduce

`python scripts/qualify.py --output runtime/new-qualification` runs eight cases serially. `python scripts/verify_lifecycle.py --output runtime/new-lifecycle` launches an isolated loopback service, makes actual cancellation requests, kills only its own reported Python PID and verifies restart behavior. Use empty directories; qualification does not overwrite prior execution artifacts.

`python scripts/publish_studies.py --source runtime/new-qualification --destination runtime/new-retained` intentionally changes the review catalog to those verified records. Keep the committed publisher bytes and original retained studies intact. Restart the workbench after changing the catalog.

`python scripts/verify_mutations.py studies/qualified/nominal-astar --output runtime/corruption.json` checks corruption rejection using temporary copies, not live data.

## Troubleshooting

- Docker missing/unavailable: inspect the run's owner log. Retained review still works. Do not bypass isolation to get a result.
- Nav2 release 1.3.14 unavailable: preserve the failed build output and explicitly review/version a new provider configuration; do not silently upgrade.
- Method drift: restart after code changes. Existing source-bound receipts remain historical; regenerate qualification before calling the new implementation validated.
- Linux output permission failure: use the current launcher, which passes the calling UID:GID. Do not grant DAC capabilities, run privileged, or make output directories world-writable. The first hosted failure and bounded follow-up are documented in [CI](CI.md).
- A workspace is already owned: close its actual preview/executor before reopening it. Do not remove active lock files or kill unrelated Docker services.
- Hard owner loss: wait for the three-second heartbeat and native shutdown. Restarting the workbench marks unpublished active jobs interrupted. Retry with a new key; the old idempotency key still identifies its original request.
- Docker daemon unreachable during cleanup: `fallback-cleanup.json` records unconfirmed cleanup. Once the daemon responds, inspect only the exact recorded `terrain-pilot-<run UUID>` and confirm both owner/run labels before stopping/removing it. No wildcard prune command is part of this project.

The UI server binds loopback. There is no multi-user authentication or production ingress. Local writable source, Docker daemon and ledger access are trusted administration boundaries.

For the separate filesystem proof, run `python scripts/verify_linux_user.py --output runtime/new-linux-user-proof`. It creates one labeled UID/GID 1001, mode-0755 tmpfs volume, demonstrates that UID 0 with all capabilities dropped cannot write, then completes actual ROS navigation as UID 1001. A proof-only internal heartbeat permits this from a Windows host; this is not a host-owner-loss test. Both named containers and the volume are removed after exact-label inspection, and the evidence is copied before tmpfs unmount. Choose an empty output path.
