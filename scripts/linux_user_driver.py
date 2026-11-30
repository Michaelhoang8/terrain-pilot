"""Native proof driver: bounded heartbeat on a Linux-owned output volume.

Only used by verify_linux_user.py. Normal executions use the external host
heartbeat in run_case.py; this driver does not simulate host-owner termination.
"""

from pathlib import Path
import shutil
import threading
import time

from pilot.ros_run import run


def main():
    output = Path("/output")
    shutil.copyfile("/app/proof-request.json", output / "request.json")
    (output / "heartbeat").write_text("0", encoding="ascii")
    stopped = threading.Event()

    def heartbeat():
        count = 0
        while not stopped.wait(0.2):
            count += 1
            (output / "heartbeat").write_text(str(count), encoding="ascii")

    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        run(output)
    finally:
        stopped.set()
        thread.join(timeout=1)
    # A tmpfs volume disappears at container unmount. Keep this proof-only
    # container alive until the host copies the already completed native files.
    deadline = time.monotonic() + 30
    while not (output / "proof-copied").exists():
        if time.monotonic() > deadline:
            raise TimeoutError("Host did not retain completed proof artifacts")
        time.sleep(0.1)


if __name__ == "__main__":
    main()
