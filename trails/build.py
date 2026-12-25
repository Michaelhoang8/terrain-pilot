"""Pack the page into one file that opens anywhere. python -m trails.build"""

import base64
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def page():
    def read(name):
        return (HERE / name).read_text(encoding="utf-8")

    def data(name):
        return base64.b64encode((HERE / name).read_bytes()).decode()

    out = read("page/source.html")
    parts = {
        "@@SHOW@@": data("page/Lilita.woff2"),
        "@@TEXT@@": data("page/Karla.woff2"),
        "@@DATA@@": read("trip.json").strip(),
        "@@SWEEPS@@": data("sweeps.gz"),
        "@@CODE@@": re.sub(r"^export ", "", read("trail.js") + read("page/page.js"), flags=re.M),
    }
    for key, value in parts.items():
        out = out.replace(key, value)
    return out


if __name__ == "__main__":
    (HERE / "index.html").write_text(page(), encoding="utf-8", newline="\n")
