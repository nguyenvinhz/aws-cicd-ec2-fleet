import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def load_config():
    return json.loads(Path(__file__).with_name("config.json").read_text(encoding="utf-8"))


def make_server(config, host="127.0.0.1", port=0):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                code, body = 200, {"version": config["version"]}
            elif self.path == "/health":
                code = 200 if config["healthy"] else 503
                body = {"status": "ok" if code == 200 else "error", "version": config["version"]}
            else:
                code, body = 404, {"error": "not found"}
            payload = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    with make_server(load_config(), host="0.0.0.0", port=8080) as server:
        server.serve_forever()
