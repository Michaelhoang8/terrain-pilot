# Provenance

## Map

The original Nav2 `tb3_sandbox.pgm` and its YAML come from commit `c7046550547d382a5186d106b0895eda02485d7c` (publisher commit date 2026-11-18). The [source manifest](../sources/nav2/manifest.json) records exact URLs, lengths and SHA256 values. The PGM SHA256 is `0103b9dfaa3b79592af71cc35d64f69cfbd3565d173160820ad8ef56cd27b3fc`.

This is the publisher's simulation map. It is not a captured robot mission, a surveyed warehouse or a Canada-specific recording. All subsequent motion/action traces were produced by this project's actual local ROS execution using an authored ideal plant.

The pinned `nav2_bringup/package.xml` declares Apache-2.0. The repository LICENSE explains its mixed-license policy and the unmarked-file default. Both original files and the full Apache text are retained. No source pixels were redrawn or relabeled as measured real-world terrain.

## Provider and transforms

The official ROS image digest and four Nav2 package versions are pinned in the [Dockerfile](../container/Dockerfile). Exact local installed versions are retained in [packages.tsv](../container/packages.tsv); each run additionally records its actual image ID/provider version strings. The ROS package index can change independently of the base image; pinned unavailable packages fail the build.

The PGM is decoded without resampling. Occupancy conversion and the row flip follow its original YAML profile. Browser rendering changes only visualization colors. The authorship of the plant, fault schedules, recovery sequence and configuration is explicit in each report and Source view.

## Typography and evidence

Michroma and Mona Sans are bundled from a pinned Google Fonts commit with original SIL OFL files. [Font provenance](../web/fonts/provenance.json) lists exact bytes and URLs. They are served locally.

Source-linked numerical/HTTP/process checks are separate from browser observations. Eleven actual root CUA captures document workbench interactions, with exact dimensions/hashes and presentation-version chronology in the screenshot manifest and browser-session record. Three actual browser downloads were checked against read-only SQLite history and their original native report/event bytes; the motion oracle was rerun against retained copies. Hosted Chromium evidence is retained only after a completed CI run. No screenshot or animation is presented as robot camera footage or real-world motion.
