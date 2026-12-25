# What runs on GitHub

Every push runs two sets of checks.

**Plain checks**, on Windows and Linux with Python 3.12 and 3.13: the unit tests, the page tests, a second reading of a saved drive by separate code, and 14 deliberately damaged copies of it that must all be refused. The lost robot's whole trip is worked out again from its laser log.

**Real navigation**, on Linux: builds the ROS 2 container, runs all eight drives, cancels one, kills the owner of another, and clicks through the pages in a real browser.

The container runs as the person who started it, so it can write its own output folder with every extra permission dropped. A cancel that arrives while the robot is still accepting its goal waits for that answer, then cancels the goal it got.

The Dockerfile fixes Nav2 at release 1.3.14. The package index drops old builds when it publishes new ones, so the build date is left open and each run records what it used.
