"""Actual Linux filesystem ownership and non-root ROS proof from any Docker host.

One owned tmpfs volume has mode 0755 and UID/GID 1001. No chmod, added container
capability, Docker socket mount or host context mutation is used. This isolates
the permission boundary from Docker Desktop's Windows bind-mount semantics.
"""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pilot import docker
from pilot.contract import digest, identity, now, request, write_json
from pilot.engine import validate_report
from pilot.map import Map
from pilot.ownership import OwnerLock
from scripts.run_case import container_command, IMAGE
from scripts.verify_reference import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    run_id = str(uuid.uuid4())
    volume = "terrain-pilot-user-" + run_id
    negative_id = run_id + "-negative"
    metadata = json.loads(docker.call(["image", "inspect", IMAGE]).stdout)[0]
    assert metadata["Config"]["Labels"]["io.terrain-pilot.image"] == "jazzy-nav2-1.3.14"
    method = identity()
    bundle = ROOT / ".runtime/user-proof-bundles" / run_id
    bundle.mkdir(parents=True)
    for folder in ("pilot", "sources/nav2"):
        for source in (ROOT / folder).iterdir():
            if source.is_file() and (folder != "pilot" or source.suffix == ".py"):
                destination = bundle / folder / source.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
    for name, expected in method["files"].items():
        raw = (ROOT / name).read_bytes()
        assert digest(raw.replace(b"\r\n", b"\n")) == expected
        destination = bundle / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw)
    driver = ROOT / "scripts/linux_user_driver.py"
    shutil.copyfile(driver, bundle / "proof_driver.py")
    admitted = {
        "run_id": run_id,
        "request": request(
            {
                "scenario": "nominal",
                "planner": "AStar",
                "start": [-1.5, -1.5],
                "goal": [1.5, 1.5],
            }
        ),
        "implementation": method,
        "source_sha256": Map().sha256,
        "image_id": metadata["Id"],
    }
    write_json(bundle / "proof-request.json", admitted)
    write_json(output / "request.json", admitted)

    def command(identifier, user, program):
        value = container_command(identifier, bundle, output, metadata["Id"])
        # This proof uses a deliberately chosen Linux UID rather than the Windows
        # host identity. Unit regressions separately exercise POSIX getuid/getgid.
        if "--user" in value:
            index = value.index("--user")
            del value[index : index + 2]
        value[value.index(metadata["Id"]) : value.index(metadata["Id"])] = [
            "--user",
            user,
        ]
        value[value.index(f"type=bind,src={output},dst=/output")] = (
            f"type=volume,src={volume},dst=/output"
        )
        return value[: value.index(metadata["Id"]) + 1] + program

    created = False
    process = None
    begun = time.monotonic()
    negative = None
    try:
        docker.call(
            [
                "volume",
                "create",
                "--label",
                "io.terrain-pilot.owner=terrain-pilot-user-proof",
                "--label",
                f"io.terrain-pilot.run={run_id}",
                "--driver",
                "local",
                "--opt",
                "type=tmpfs",
                "--opt",
                "device=tmpfs",
                "--opt",
                "o=uid=1001,gid=1001,mode=0755,size=32m",
                volume,
            ]
        )
        created = True
        negative_command = command(
            negative_id,
            "0:0",
            [
                "python3",
                "-c",
                "from pathlib import Path; import json,os; p=Path('/output'); s=p.stat(); print(json.dumps({'uid':os.getuid(),'output_uid':s.st_uid,'output_gid':s.st_gid,'mode':oct(s.st_mode&0o777)}),flush=True); (p/'forbidden').write_text('must fail')",
            ],
        )
        negative = subprocess.run(
            negative_command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert negative.returncode != 0 and "PermissionError" in negative.stderr
        ownership = json.loads(negative.stdout.splitlines()[-1])
        assert ownership == {
            "uid": 0,
            "output_uid": 1001,
            "output_gid": 1001,
            "mode": "0o755",
        }
        write_json(
            output / "permission-control.json",
            {
                "command": negative_command,
                "returncode": negative.returncode,
                "stdout": negative.stdout,
                "stderr": negative.stderr,
                "ownership": ownership,
            },
        )
        native_command = command(
            run_id, "1001:1001", ["python3", "/app/proof_driver.py"]
        )
        write_json(output / "command.json", native_command)
        with (output / "runner.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                native_command,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            deadline = time.monotonic() + 150
            while process.poll() is None:
                if '"outcome":' in (output / "runner.log").read_text(encoding="utf-8"):
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError("Native proof exceeded bounded runtime")
                time.sleep(0.2)
            docker.call(
                ["cp", "terrain-pilot-" + run_id + ":/output/.", str(output)],
                timeout=20,
            )
            docker.call(
                [
                    "exec",
                    "terrain-pilot-" + run_id,
                    "python3",
                    "-c",
                    "from pathlib import Path; Path('/output/proof-copied').touch()",
                ],
            )
            process.wait(timeout=150)
        owned = docker.inspect_owned(run_id)
        assert owned is not None and not owned["State"]["Running"]
        assert owned["Config"]["User"] == "1001:1001"
        assert owned["HostConfig"]["CapDrop"] == ["ALL"]
        assert owned["HostConfig"]["CapAdd"] in (None, [])
        assert owned["HostConfig"]["SecurityOpt"] == ["no-new-privileges"]
        write_json(
            output / "container.json",
            {
                "image_id": owned["Image"],
                "execution_user": owned["Config"]["User"],
                "limits": {
                    "memory": owned["HostConfig"]["Memory"],
                    "memory_swap": owned["HostConfig"]["MemorySwap"],
                    "nano_cpus": owned["HostConfig"]["NanoCpus"],
                    "network": owned["HostConfig"]["NetworkMode"],
                    "read_only": owned["HostConfig"]["ReadonlyRootfs"],
                    "pids": owned["HostConfig"]["PidsLimit"],
                },
                "state": owned["State"],
                "elapsed_s": time.monotonic() - begun,
            },
        )
        assert process.returncode == 0
        assert identity() == method
        report, _, _ = validate_report(output, admitted)
        reference = verify(output)
        assert report["outcome"] == "succeeded"
        write_json(output / "reference.json", reference)
    finally:
        for identifier in (negative_id, run_id):
            owned = docker.stop_owned(identifier)
            if owned is not None:
                docker.call(["rm", "terrain-pilot-" + identifier])
        if process is not None:
            docker.reap(process)
        if created:
            volume_info = json.loads(docker.call(["volume", "inspect", volume]).stdout)[
                0
            ]
            assert volume_info["Labels"] == {
                "io.terrain-pilot.owner": "terrain-pilot-user-proof",
                "io.terrain-pilot.run": run_id,
            }
            docker.call(["volume", "rm", volume])
    assert (
        docker.inspect_owned(run_id) is None
        and docker.inspect_owned(negative_id) is None
    )
    assert (
        volume
        not in docker.call(
            ["volume", "ls", "--format", "{{.Name}}"]
        ).stdout.splitlines()
    )
    write_json(
        output / "proof.json",
        {
            "schema": "terrain-linux-user-proof/v1",
            "checked_utc": now(),
            "run_id": run_id,
            "implementation": method,
            "driver_sha256_lf": digest(driver.read_bytes().replace(b"\r\n", b"\n")),
            "negative_control": "UID 0 with all capabilities dropped cannot write to UID/GID 1001, mode 0755 output",
            "positive": "UID/GID 1001 completed actual Nav2 actions and independent reconciliation",
            "cleanup": {
                "both_owned_containers_absent": True,
                "owned_tmpfs_volume_absent": True,
            },
            "scope": "Linux filesystem/native proof driven from Windows Docker Desktop. Internal proof heartbeat; this is not a new host-owner-loss drill or a hosted POSIX runner result.",
            "reference": reference,
        },
    )
    print(
        json.dumps(
            {
                "run_id": run_id,
                "outcome": report["outcome"],
                "samples": len(report["samples"]),
                "cleanup": "passed",
            }
        )
    )


if __name__ == "__main__":
    with OwnerLock(ROOT / "runtime/ros-execution.lock"):
        main()
