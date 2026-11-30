import http.client
import json
import tempfile
import threading
import unittest

from pilot.engine import Engine
from pilot.server import Server


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.engine = Engine(cls.directory.name, start=False)
        cls.server = Server(("127.0.0.1", 0), cls.engine)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.engine.close()
        cls.directory.cleanup()

    def call(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5
        )
        try:
            connection.request(method, path, body, headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_actual_source_and_fixed_asset_allowlist(self):
        status, _, raw = self.call("GET", "/api/map")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(raw)["cells"]), 147456)
        for path in ("/.git/config", "/../../run.py", "/web/../pilot/contract.py"):
            self.assertEqual(self.call("GET", path)[0], 404)
        self.assertEqual(self.call("GET", "/api/map?arbitrary=1")[0], 400)

    def test_wrong_origin_and_missing_mutation_header_are_rejected(self):
        body = "{}"
        self.assertEqual(
            self.call("POST", "/api/runs", body, {"Content-Type": "application/json"})[
                0
            ],
            400,
        )
        headers = {
            "Content-Type": "application/json",
            "X-Terrain-Request": "1",
            "Origin": "https://example.org",
        }
        self.assertEqual(self.call("POST", "/api/runs", body, headers)[0], 400)
        self.assertEqual(
            self.call("GET", "/api/map", headers={"Host": "example.org"})[0], 400
        )

    def test_strict_json_duplicate_trailing_nonfinite_and_shape(self):
        headers = {"Content-Type": "application/json", "X-Terrain-Request": "1"}
        for body in (
            '{"key":"one","key":"two"}',
            "{}{}",
            '{"key":NaN}',
            "[]",
            "null",
            '{"revision":true}',
        ):
            self.assertEqual(
                self.call("POST", "/api/runs", body, headers)[0], 400, body
            )

    def test_real_queue_retry_and_revisioned_cancel_without_native_launch(self):
        body = {
            "key": "http-request",
            "request": {
                "scenario": "nominal",
                "planner": "AStar",
                "start": [-1.5, -1.5],
                "goal": [1.5, 1.5],
            },
        }
        headers = {"Content-Type": "application/json", "X-Terrain-Request": "1"}
        status, _, raw = self.call("POST", "/api/runs", json.dumps(body), headers)
        self.assertEqual(status, 201)
        row = json.loads(raw)
        self.assertEqual(
            self.call("POST", "/api/runs", json.dumps(body), headers)[0], 200
        )
        path = "/api/runs/" + row["id"]
        self.assertEqual(self.call("GET", path + "/export")[0], 400)
        self.assertEqual(
            self.call("POST", path + "/cancel", '{"revision":9}', headers)[0], 409
        )
        self.assertEqual(
            self.call("POST", path + "/cancel", '{"revision":1}', headers)[0], 200
        )
        self.assertEqual(
            self.call("POST", path + "/cancel", '{"revision":2}', headers)[0], 409
        )


if __name__ == "__main__":
    unittest.main()
