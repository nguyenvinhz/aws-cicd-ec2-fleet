import json
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from server import make_server


class AppTests(unittest.TestCase):
    def request(self, path, healthy=True):
        config = {"version": "unit-test", "healthy": healthy}
        with make_server(config) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}{path}"
                try:
                    response = urlopen(url, timeout=3)
                except HTTPError as error:
                    response = error
                with response:
                    return response.status, json.load(response)
            finally:
                server.shutdown()
                thread.join(timeout=3)

    def test_version(self):
        code, body = self.request("/")
        self.assertEqual(code, 200)
        self.assertEqual(body["version"], "unit-test")

    def test_healthy(self):
        code, body = self.request("/health")
        self.assertEqual((code, body["status"]), (200, "ok"))

    def test_unhealthy_is_503(self):
        code, body = self.request("/health", healthy=False)
        self.assertEqual((code, body["status"]), (503, "error"))

    def test_unknown_path(self):
        code, _ = self.request("/missing")
        self.assertEqual(code, 404)
