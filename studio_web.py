# -*- coding: utf-8 -*-
"""应用工坊专用零依赖 Web 后端。

from studio_web import StudioApp
app = StudioApp("示例")

@app.get("/api/hello")
def hello(query):
    return {"ok": True}

@app.post("/api/echo")
def echo(payload):
    return {"received": payload}

if __name__ == "__main__":
    app.run()

只监听 127.0.0.1；静态文件限项目目录，不列出目录，不允许路径越界。
这不是生产服务器，也不是安全沙箱；不要把端口暴露到公网。
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

MAX_BODY = 2 * 1024 * 1024


class StudioApp:
    def __init__(self, title="Studio App", root=None):
        self.title = title
        self.root = Path(root or os.environ.get("XIAOMOXING_APP_ROOT") or Path.cwd()).resolve()
        self.port = int(os.environ.get("XIAOMOXING_APP_PORT") or 8765)
        self.get_routes = {}
        self.post_routes = {}

    def get(self, path):
        def register(fn):
            self.get_routes[path] = fn
            return fn
        return register

    def post(self, path):
        def register(fn):
            self.post_routes[path] = fn
            return fn
        return register

    def run(self, host="127.0.0.1"):
        app = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "XiaoMoXingStudio/1.0"

            def log_message(self, fmt, *args):
                print("[web] " + (fmt % args), flush=True)

            def _host_allowed(self):
                host = (self.headers.get("Host") or "").split(":")[0].lower()
                return host in ("127.0.0.1", "localhost")

            def _origin_allowed(self):
                origin = self.headers.get("Origin")
                if not origin:
                    return True
                try:
                    parsed = urlsplit(origin)
                    return parsed.hostname in ("127.0.0.1", "localhost")
                except ValueError:
                    return False

            def _send(self, status, body=b"", content_type="application/json; charset=utf-8"):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                if self.command != "HEAD" and body:
                    self.wfile.write(body)

            def _json(self, value, status=200):
                self._send(status, json.dumps(value, ensure_ascii=False).encode("utf-8"))

            def do_HEAD(self):
                self.do_GET()

            def do_GET(self):
                if not self._host_allowed():
                    self._json({"error": "invalid host"}, 400); return
                parsed = urlsplit(self.path)
                path = parsed.path
                if path == "/api/health":
                    self._json({"ok": True, "title": app.title}); return
                if path in app.get_routes:
                    try:
                        query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
                        self._json(app.get_routes[path](query))
                    except Exception as exc:
                        traceback.print_exc()
                        self._json({"error": type(exc).__name__, "message": str(exc)}, 500)
                    return
                self._static(path)

            def do_POST(self):
                if not self._host_allowed() or not self._origin_allowed():
                    self._json({"error": "cross-origin request rejected"}, 403); return
                path = urlsplit(self.path).path
                if path not in app.post_routes:
                    self._json({"error": "not found"}, 404); return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    if length < 0 or length > MAX_BODY:
                        self._json({"error": "body too large"}, 413); return
                    raw = self.rfile.read(length) if length else b"{}"
                    content_type = (self.headers.get("Content-Type") or "").split(";")[0].lower()
                    if content_type == "application/json":
                        payload = json.loads(raw.decode("utf-8") or "{}")
                    elif content_type in ("application/x-www-form-urlencoded", "multipart/form-data"):
                        if content_type.startswith("multipart/"):
                            self._json({"error": "multipart 请在应用中自行处理，或改用 JSON"}, 415); return
                        payload = {k: v[-1] for k, v in parse_qs(raw.decode("utf-8")).items()}
                    else:
                        try:
                            payload = json.loads(raw.decode("utf-8") or "{}")
                        except json.JSONDecodeError:
                            payload = {"text": raw.decode("utf-8", "replace")}
                    self._json(app.post_routes[path](payload))
                except Exception as exc:
                    traceback.print_exc()
                    self._json({"error": type(exc).__name__, "message": str(exc)}, 500)

            def _static(self, url_path):
                rel = unquote(url_path)
                if rel in ("", "/"):
                    rel = "/index.html"
                try:
                    candidate = (app.root / rel.lstrip("/")).resolve()
                    candidate.relative_to(app.root)
                except (OSError, ValueError):
                    self._json({"error": "forbidden"}, 403); return
                blocked = {".py", ".log", ".pem", ".key", ".env", ".pyc", ".sqlite3"}
                sensitive_name = any(word in candidate.name.lower() for word in (
                    "credential", "secret", "token", "password"))
                if (not candidate.is_file() or candidate.suffix.lower() in blocked
                        or candidate.name.lower() == "app.json" or sensitive_name
                        or any(part.startswith(".") for part in candidate.relative_to(app.root).parts)):
                    self._json({"error": "not found"}, 404); return
                content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
                if content_type.startswith("text/") or content_type in ("application/javascript", "image/svg+xml"):
                    content_type += "; charset=utf-8"
                try:
                    self._send(200, candidate.read_bytes(), content_type)
                except OSError:
                    self._json({"error": "read failed"}, 500)

        server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        server.daemon_threads = True
        print(f"[studio] {self.title} -> http://127.0.0.1:{self.port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    StudioApp().run()
