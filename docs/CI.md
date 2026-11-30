# Hosted execution and Linux ownership correction

The first hosted [Navigation qualification run 46338521248](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/46338521248) used commit `10587a045f32a6fe6e76a0089a17146f55bea64c`. All four Windows/Linux core jobs passed. The actual ROS job failed before lifecycle configuration with `PermissionError` while creating `/output/effective-parameters.yaml`. The [original run metadata](../evidence/ci/46338521248/run.json) and complete [native failure artifact](../evidence/ci/46338521248/actual-navigation-evidence/) are preserved byte-for-byte. This run did not produce hosted browser evidence or a successful Linux navigation claim.

The Linux runner owned its mode-0755 bind directory. Default container UID 0, with every capability dropped, could not bypass another user's write permissions. Docker Desktop's Windows bind mount had not exposed that boundary during local qualification.

The launcher now passes the POSIX host UID:GID. Network isolation, dropped capabilities, read-only root/source and resource limits are unchanged. Two command regressions verify POSIX identity and the Windows branch. Two further regressions verify exact historical source resolution and rejection of altered, missing or unbound snapshots.

A separate ledger/review regression confirms all eight retained reports still expose their original method while a newly admitted request binds the current source. The final local suite passes 30 Python and 15 Node tests, with all 14 original corruption mutations rejected again. [Historical recheck](../evidence/historical-recheck.json) freshly reconciles all eleven historical records and 6,873 samples without replacing their original receipts.

## Actual local Linux permission proof

[Proof receipt](../evidence/linux-user-proof/proof.json), [negative control](../evidence/linux-user-proof/permission-control.json), [native report](../evidence/linux-user-proof/report.json) and [independent reconciliation](../evidence/linux-user-proof/reference.json) retain a separate real execution on the pinned Linux ROS image.

The proof creates one labeled tmpfs volume owned by UID/GID 1001 with mode 0755. UID 0 with all capabilities dropped receives a real `PermissionError`; UID 1001 completes the actual planner/controller action on that same ownership profile. There are no added capabilities or broad chmod operations. Both owned containers and the volume are removed after retaining the output.

The successful run contains 1,050 samples and 490 events, reaches 0.077343 m from the goal, and reaps both Nav2 servers with exit 0. Independent motion error is at most 4.44e-16 m/rad; rectangle-clearance error is at most 1.50e-15 m. These are numerical reconciliation errors on one observed execution, not physical localization accuracy or performance guarantees.

This was orchestrated from Windows Docker Desktop. The proof driver maintains its own bounded heartbeat and keeps the completed container alive briefly for artifact transfer before tmpfs unmount. It does not reproduce the POSIX host launch end to end or rerun host-owner termination. The first proof harness attempt completed native execution but tried copying after tmpfs unmount and therefore could not retain the report; the final harness explicitly copies before shutdown. This artifact-transfer correction is separate from the application bind-mount permission fix.

## Historical evidence and next hosted run

The original eight cases, three actual browser downloads, catalog and eleven screenshots keep their original method hashes. Their complete source snapshot is retained and freshly rechecked; no report is attributed to code that did not execute it. The current method and later native proof are separately identified in [validation](../evidence/validation.json).

The workflow still runs all eight scenarios, real cancellation/owner-loss checks and the Chromium workflow on Ubuntu 24.04. At this correction's local handoff, a successful hosted rerun is pending. Local native evidence does not stand in for that result.
