"""Loopback-only navigation workbench; no user-selected commands or robot addresses."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import threading
from urllib.parse import unquote, urlsplit

from .contract import ROOT, canonical
from .engine import Engine
from .store import Conflict


def strict_json(raw):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = value
        return result

    return json.loads(
        raw,
        object_pairs_hook=pairs,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON")),
    )


# The lost robot's page is one file with its fonts, data and code inside.
ONE_FILE = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "font-src data:; frame-ancestors 'none'; base-uri 'none'"
)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, engine):
        self.engine = engine
        self.requests = threading.BoundedSemaphore(8)
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *_):
        pass

    def send(self, raw, kind="application/json", status=200, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            ONE_FILE
            if getattr(self, "whole_page", False)
            else "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        if filename:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def host(self):
        values = self.headers.get_all("Host", [])
        port = self.server.server_port
        if len(values) != 1 or values[0] not in (
            f"127.0.0.1:{port}",
            f"localhost:{port}",
        ):
            raise ValueError("Use the exact local loopback origin")

    def dispatch(self):
        if not self.server.requests.acquire(blocking=False):
            self.send(canonical({"error": "Local request limit reached"}), status=429)
            return
        try:
            self.host()
            parsed = urlsplit(self.path)
            if parsed.query or parsed.scheme or parsed.netloc or parsed.fragment:
                raise ValueError(
                    "Use an origin-relative path without query or fragment"
                )
            path = unquote(parsed.path)
            engine = self.server.engine
            if self.command in ("GET", "HEAD"):
                if path == "/api/map":
                    return self.send(canonical(engine.world.describe()))
                if path == "/api/runs":
                    return self.send(canonical(engine.listing()))
                found = re.fullmatch(r"/api/runs/([a-z0-9-]{1,64})(/export)?", path)
                if found:
                    detail = engine.detail(found[1])
                    return self.send(
                        canonical(detail),
                        filename=f"terrain-{found[1]}.json" if found[2] else None,
                    )
                assets = {
                    "/": ("web/index.html", "text/html"),
                    "/trails/": ("trails/index.html", "text/html"),
                    "/legacy": ("index.html", "text/html"),
                    "/app.js": ("app.js", "text/javascript"),
                    "/core.js": ("core.js", "text/javascript"),
                    "/style.css": ("style.css", "text/css"),
                }
                assets.update(
                    {
                        "/web/" + name: ("web/" + name, kind)
                        for name, kind in (
                            ("app.js", "text/javascript"),
                            ("style.css", "text/css"),
                            ("legacy.css", "text/css"),
                        )
                    }
                )
                for file in (ROOT / "web/fonts").glob("*.woff2"):
                    assets["/web/fonts/" + file.name] = (
                        "web/fonts/" + file.name,
                        "font/woff2",
                    )
                if path in assets:
                    name, kind = assets[path]
                    self.whole_page = path == "/trails/"
                    return self.send((ROOT / name).read_bytes(), kind)
                raise KeyError("Unknown resource")
            if self.command == "POST":
                origin = self.headers.get_all("Origin", [])
                if (
                    len(origin) > 1
                    or origin
                    and origin[0]
                    not in (
                        f"http://127.0.0.1:{self.server.server_port}",
                        f"http://localhost:{self.server.server_port}",
                    )
                ):
                    raise ValueError("Cross-origin mutation rejected")
                if self.headers.get_all("X-Terrain-Request") != ["1"]:
                    raise ValueError("Missing local request header")
                if self.headers.get_all("Content-Type") != [
                    "application/json"
                ] or self.headers.get("Transfer-Encoding"):
                    raise ValueError("Use bounded application/json")
                lengths = self.headers.get_all("Content-Length", [])
                if (
                    len(lengths) != 1
                    or not lengths[0].isdigit()
                    or not 0 < int(lengths[0]) <= 16384
                ):
                    raise ValueError("Body length must be between 1 and 16384 bytes")
                self.connection.settimeout(5)
                raw = self.rfile.read(int(lengths[0]))
                if len(raw) != int(lengths[0]):
                    raise ValueError("Incomplete request body")
                value = strict_json(raw)
                if path == "/api/runs":
                    if not isinstance(value, dict) or set(value) != {"key", "request"}:
                        raise ValueError("Expected key and request")
                    result, created = engine.submit(value["key"], value["request"])
                    return self.send(canonical(result), status=201 if created else 200)
                found = re.fullmatch(r"/api/runs/([a-z0-9-]{1,64})/cancel", path)
                if found:
                    if not isinstance(value, dict) or set(value) != {"revision"}:
                        raise ValueError("Expected revision")
                    return self.send(
                        canonical(engine.cancel(found[1], value["revision"]))
                    )
                raise KeyError("Unknown mutation")
            raise ValueError("Unsupported method")
        except ConnectionError:
            self.close_connection = True
        except Conflict as error:
            self.send(canonical({"error": str(error)}), status=409)
        except KeyError as error:
            self.send(canonical({"error": str(error)}), status=404)
        except (
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
            TimeoutError,
        ) as error:
            self.send(canonical({"error": str(error)[:500]}), status=400)
        except Exception:
            self.send(
                canonical(
                    {"error": "Local execution failed; inspect the owned run log"}
                ),
                status=500,
            )
        finally:
            self.server.requests.release()

    do_GET = do_HEAD = do_POST = dispatch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8919)
    parser.add_argument("--runtime")
    args = parser.parse_args()
    engine = Engine(args.runtime)
    server = Server(("127.0.0.1", args.port), engine)
    print(f"Terrain Pilot: http://127.0.0.1:{server.server_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        engine.close()


if __name__ == "__main__":
    main()
