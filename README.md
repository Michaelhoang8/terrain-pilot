# The robot that lost its way

In 2003 a robot drove round a lab in Seattle for 45 minutes, counting its own wheel turns to know where it was. It ended up drawing rooms on top of rooms. This works out where it really went, from nothing but its laser and its wheels.

![The robot’s own map turns into a scribble, then the same drive comes out as a clean floor plan](docs/images/robot.webp)

**Try it:** download [`trails/index.html`](trails/index.html) and open it. It’s one file and works offline.

Watch the drive with three ways of keeping track, or line up two laser sweeps by hand and see how close you get.

| | How it keeps track | Off by |
| --- | --- | --- |
| 🟢 | Count the wheels | 7.4 m |
| 🟦 | Line up the walls | 1.0 m |
| ◆ | Remember the rooms | 2.8 cm |

That’s the average miss against 2,984 moves that people checked by hand. In 2009 researchers scored three well-known methods on this same drive, and the closest was [off by 3.1 cm](https://www.ipb.uni-bonn.de/wp-content/papercite-data/pdf/burgard09iros.pdf).

This is called SLAM, and all of it is [written from scratch here](trails/slam.py) in under 200 lines of Python: matching sweeps, spotting places it has been before, and settling 2,751 positions at once. The whole drive takes about a minute.

## The drive replay

Once a robot has a map, it has to get somewhere. Here a simulated one crosses a small arena using the real ROS 2 navigation programs.

![The replay: a robot’s planned and driven path through an arena of posts](docs/images/replay.webp)

It comes with eight finished drives. In some, things go wrong: the wheels stall, it stops hearing where it is, or the goal is inside a wall. You only need Python 3.12:

```sh
python -m pip install -r requirements-lock.txt
python run.py --port 8919
```

Open http://127.0.0.1:8919. To run new drives, you need Docker:

```sh
docker build -f container/Dockerfile -t terrain-pilot-ros:jazzy-v1 .
```

- **When it fails, it says why.** A stalled drive gives up, plans again and tries again, and both tries are kept.
- **Every drive is checked by separate code** that works out the robot’s motion and its gap to each wall another way.
- **Tampering shows.** All 14 altered copies of a drive are refused.
- **Cancel always lands,** even while the robot is still accepting its goal.

There’s also a page where you can [draw your own map](docs/LEGACY.md) and watch a route planner search it, at `/legacy`.

<details>
<summary><b>Good to know</b></summary>

- The lab recording is real. The replay’s robot is a simulated circle that always knows where it is, so the two parts don’t share a robot.
- The map is worked out after the drive, not while it’s happening.
- “Line up the walls” drifts, so its score can change a little from one computer to another. “Remember the rooms” doesn’t.
- One flat laser can’t see tables above it or steps below it.
- More: [how it’s built](docs/ARCHITECTURE.md), [how to run it](docs/RUNBOOK.md), [where the data comes from](docs/PROVENANCE.md), [what the checks cover](docs/CI.md), [what it guards against](docs/THREAT-MODEL.md).

</details>

## Checking it

```sh
python -m unittest discover -s tests
node --test
```

The tests drive the real trip again and compare every position. They also send a pretend robot with bad wheels round a made-up room, where the right answer is known exactly.

Code: [MIT](LICENSE). The lab recording is Dieter Fox’s, in the public domain (CC0). The arena map is from Nav2, under Apache-2.0. Fonts: Lilita One and Karla, under the SIL Open Font License. [Details](THIRD_PARTY.md).
