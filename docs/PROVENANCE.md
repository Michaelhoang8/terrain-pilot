# Provenance

## Map

The original Nav2 `tb3_sandbox.pgm` and its YAML come from commit `c7046550547d382a5186d106b0895eda02485d7c` (publisher commit date 2026-11-18). The [source manifest](../sources/nav2/manifest.json) records exact URLs, lengths and SHA256 values. The PGM SHA256 is `0103b9dfaa3b79592af71cc35d64f69cfbd3565d173160820ad8ef56cd27b3fc`.

This is the publisher's simulation map. It is not a captured robot mission, a surveyed warehouse or a Canada-specific recording. All subsequent motion/action traces were produced by this project's actual local ROS execution using an authored ideal plant.

The pinned `nav2_bringup/package.xml` declares Apache-2.0. The repository LICENSE explains its mixed-license policy and the unmarked-file default. Both original files and the full Apache text are retained. No source pixels were redrawn or relabeled as measured real-world terrain.

## Provider and transforms

The official ROS image digest and the Nav2 release (1.3.14) are pinned in the [Dockerfile](../container/Dockerfile). The build date is not pinned, because the ROS package index removes old builds when it publishes new ones. Versions installed for the original local studies are retained in [packages.tsv](../container/packages.tsv); each run also records its own image ID and package versions. If release 1.3.14 is no longer offered, the build fails.

The PGM is decoded without resampling. Occupancy conversion and the row flip follow its original YAML profile. Browser rendering changes only visualization colors. The authorship of the plant, fault schedules, recovery sequence and configuration is explicit in each report and Source view.

## The lost robot

`trails/sweeps.gz` and the wheel positions in `trails/trip.json` come from the Intel Research Lab log recorded by Dieter Fox, in the Radish robotics archive at MIT ([intel_lab](http://hdl.handle.net/1721.1/62287), CC0 1.0). One sweep is kept each time the robot has gone 25 cm or turned 0.2 radians, 2,751 of 13,631.

The score uses 2,984 hand-checked moves from the University of Freiburg's SLAM benchmark. They aren't copied here. `python -m trails.record intel.clf intel.relations` works everything out again from the two original files. The 2009 score on the page is from Burgard and others, [A Comparison of SLAM Algorithms Based on a Graph of Relations](https://www.ipb.uni-bonn.de/wp-content/papercite-data/pdf/burgard09iros.pdf), Table I.

## Fonts

Lilita One and Karla are bundled with their SIL Open Font Licences.

## Historical implementation receipts

The eight retained studies and three browser-created executions bind method `1152808f1e6722913f29e406b9f8e54992458a28cb8baad65b4b55df7700780d`. Its complete 12-file canonical-LF source inventory is retained in [this snapshot](../evidence/method-snapshots/1152808f1e6722913f29e406b9f8e54992458a28cb8baad65b4b55df7700780d/snapshot.json), from original published commit `10587a045f32a6fe6e76a0089a17146f55bea64c`. No old report or image was relabeled to the later Linux launcher fix.

The current independent verifier records its own source hash and the method source directory it actually checked. Historical resolution requires the exact filename inventory, its canonical digest, the matching snapshot receipt, and each retained source hash. Unknown or modified snapshots fail. This preserves executable-source provenance; it does not rerun the old operating environment or prove a current algorithm equivalent to a historical one. The numerical formulas are unchanged in this launcher-only correction. [CI evidence](CI.md) separates the original failed hosted run, the local Linux permission/native proof, and later hosted validation.

The subsequent UID implementation `e36f4701d20d0bcfcba4bf3fb8dd54a97f2d0c38f0c39ac8d378ff8020ba8eec` is also retained as an [exact source snapshot](../evidence/method-snapshots/e36f4701d20d0bcfcba4bf3fb8dd54a97f2d0c38f0c39ac8d378ff8020ba8eec/snapshot.json). Its eight successful hosted scenarios and UID proof retain that identity. The current source changes the controller acceptance/cancellation boundary; it does not change the map or motion equations. New native lifecycle evidence identifies the current method separately. Neither historical native data nor browser captures were regenerated merely to update a source label.
