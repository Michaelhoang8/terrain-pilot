# Hosted execution and Linux ownership correction

## Refresh for new Nav2 package builds

In December the ROS package index removed the November 9 builds that the Dockerfile named, so the image could no longer be built. Nav2 itself is still release 1.3.14. The Dockerfile now fixes the release and leaves the build date open.

[Run 51694702117](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/51694702117) passed all five jobs on the December 15 builds: eight navigation cases, user cancellation, owner loss, fourteen rejected alterations and the browser workflow. The [run summary](../evidence/ci/51694702117/run.json) lists the exact packages and results, read from the job log. The full files stay on the run page for 14 days and are not copied here.

The earlier method `8529f583d381d98d779d975a5affcbf5b621b5eaa6e3410849915e3f40fc8f3d` is kept as a [source snapshot](../evidence/method-snapshots/8529f583d381d98d779d975a5affcbf5b621b5eaa6e3410849915e3f40fc8f3d/snapshot.json), so the older records still check against the code that produced them.

## Completed hosted validation

[Run 46342895770](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/46342895770) at `6df0d662d5c0c9fbc56a3bb770bdf02c869dd213` passed all five jobs. The full [original artifact](../evidence/ci/46342895770/actual-navigation-evidence/) contains eight ROS qualification cases, actual user-cancel and hard-owner-loss evidence, fourteen rejected corruption mutations, and the successful Chromium workflow. [Run metadata](../evidence/ci/46342895770/run.json) binds the commit and verified ZIP digest; [the original-file manifest](../evidence/ci/46342895770/manifest.json) hashes all 154 extracted files.

A fresh [independent recheck](../evidence/ci/46342895770/qualification-recheck.json) verifies the eight retained hosted cases and 4,693 samples without rerunning ROS. The browser created Dijkstra run `7e817247-25ea-498a-9961-e16795494770`, downloaded its terminal evidence, and checked persistence and the 390 px interface. Its [workflow receipt](../evidence/ci/46342895770/actual-navigation-evidence/evidence/ci-browser/workflow.json), seven PNGs, network log and [original recording](../evidence/ci/46342895770/actual-navigation-evidence/evidence/ci-browser/video/c9c924061e4a1a861a81f16b237265a2.webm) are retained. The temporary browser-run native workspace is not included; the separate qualification and lifecycle files are retained in full.

The [MP4 compatibility copy](../evidence/ci/46342895770/browser-workflow.mp4) preserves all 616 frames at 1440 by 1000 and every presentation timestamp, from 0 through 24.6 seconds. Both videos decode fully with FFmpeg's error gate. [Conversion metadata](../evidence/ci/46342895770/video-conversion.json) records exact commands and hashes; H.264 encoding is lossy, with no edits, overlays or speed changes. The eleven local browser JPEGs remain separately attributed to their original executions.

The following sections preserve the earlier failures and fixes in chronological order.

The first hosted [Navigation qualification run 46338521248](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/46338521248) used commit `10587a045f32a6fe6e76a0089a17146f55bea64c`. All four Windows/Linux core jobs passed. The actual ROS job failed before lifecycle configuration with `PermissionError` while creating `/output/effective-parameters.yaml`. The [original run metadata](../evidence/ci/46338521248/run.json) and complete [native failure artifact](../evidence/ci/46338521248/actual-navigation-evidence/) are preserved byte-for-byte. This run did not produce hosted browser evidence or a successful Linux navigation claim.

The Linux runner owned its mode-0755 bind directory. Default container UID 0, with every capability dropped, could not bypass another user's write permissions. Docker Desktop's Windows bind mount had not exposed that boundary during local qualification.

The launcher now passes the POSIX host UID:GID. Network isolation, dropped capabilities, read-only root/source and resource limits are unchanged. Two command regressions verify POSIX identity and the Windows branch. Two further regressions verify exact historical source resolution and rejection of altered, missing or unbound snapshots.

A separate ledger/review regression confirms all eight retained reports still expose their original method while a newly admitted request binds the current source. [Historical recheck](../evidence/historical-recheck.json) freshly reconciles all eleven historical records and 6,873 samples without replacing their original receipts.

## Actual local Linux permission proof

[Proof receipt](../evidence/linux-user-proof/proof.json), [negative control](../evidence/linux-user-proof/permission-control.json), [native report](../evidence/linux-user-proof/report.json) and [independent reconciliation](../evidence/linux-user-proof/reference.json) retain a separate real execution on the pinned Linux ROS image.

The proof creates one labeled tmpfs volume owned by UID/GID 1001 with mode 0755. UID 0 with all capabilities dropped receives a real `PermissionError`; UID 1001 completes the actual planner/controller action on that same ownership profile. There are no added capabilities or broad chmod operations. Both owned containers and the volume are removed after retaining the output.

The successful run contains 1,050 samples and 490 events, reaches 0.077343 m from the goal, and reaps both Nav2 servers with exit 0. Independent motion error is at most 4.44e-16 m/rad; rectangle-clearance error is at most 1.50e-15 m. These are numerical reconciliation errors on one observed execution, not physical localization accuracy or performance guarantees.

This was orchestrated from Windows Docker Desktop. The proof driver maintains its own bounded heartbeat and keeps the completed container alive briefly for artifact transfer before tmpfs unmount. It does not reproduce the POSIX host launch end to end or rerun host-owner termination. The first proof harness attempt completed native execution but tried copying after tmpfs unmount and therefore could not retain the report; the final harness explicitly copies before shutdown. This artifact-transfer correction is separate from the application bind-mount permission fix.

## Second hosted run: cancellation during goal acceptance

[Run 46340203162](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/46340203162) passed all four core jobs and all eight actual Linux ROS scenarios. A [fresh independent recheck](../evidence/ci-46340203162-recheck.json) verifies those eight original artifacts against their historical source snapshot. The later lifecycle step failed: cancellation arrived while the controller's goal-acceptance future was pending, and the client raised before retaining its handle. The report said cancelled but contained no terminal controller attempt. The original [failed artifact](../evidence/ci/46340203162/actual-navigation-evidence/) remains unchanged; this was a real lifecycle defect, not an assertion to suppress.

The current client waits for the already-dispatched goal's acceptance within its existing deadline, then issues CancelGoal against the accepted handle and collects the terminal result. It rechecks cancellation after discovery and destroys the client on discovery/acceptance failure. Six controlled tests execute the actual method ASTs with delayed future doubles; they cover user cancellation and owner loss during acceptance, cancellation before/during discovery, discovery failure and a missing acceptance reply. These are host unit tests, not ROS executions.

The fresh [actual lifecycle drill](../evidence/acceptance-lifecycle/lifecycle.json) uses the real loopback API and real ROS actions. Its stronger gate requires one accepted UUID, one successful CancelGoal response with one cancelling goal, and ordered terminal status 5. User cancellation produced 210 samples; hard owner termination produced 356. [Copied-byte and read-only SQLite verification](../evidence/acceptance-lifecycle/verification.json) confirms the cancelled report was published and the owner-loss stage remained unpublished after restart. Both native servers were reaped and owned containers removed. No added sleep is used to avoid the race.

The final local suite passes 36 Python and 15 Node tests; all 14 corruption checks remain intact. Independent peer source review confirmed the bounded acceptance and discovery cleanup changes. A full hosted run of the current method is still pending at handoff.

## Historical evidence and next hosted run

The [third hosted run, 46342178918](https://github.com/Michaelhoang8/terrain-pilot/actions/runs/46342178918), passed all eight native scenarios, the real user-cancellation and hard-owner-loss lifecycle checks, all fourteen corruption checks, catalog publication, and all four core jobs. Its [unmodified artifact and metadata](../evidence/ci/46342178918/run.json) are retained. The subsequent browser test stopped because Playwright's dynamic predicate evaluation was blocked by the application's Content Security Policy. Browser completion is not claimed for this run.

The test now waits using locator assertions: playback must advance the scrubber, and a newly selected UUID must expose its own enabled export link within the explicit 120-second completion bound. Application CSP, native code, and method identity remain unchanged. A full hosted run including this test correction remains pending.

The original eight cases, three actual browser downloads, catalog and eleven screenshots keep their original method hashes. Their complete source snapshot is retained and freshly rechecked; no report is attributed to code that did not execute it. The current method and later native proof are separately identified in [validation](../evidence/validation.json).

The workflow still runs all eight scenarios, real cancellation/owner-loss checks and the Chromium workflow on Ubuntu 24.04. At this correction's local handoff, a successful hosted rerun is pending. Local native evidence does not stand in for that result.
