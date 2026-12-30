# -*- coding: utf-8 -*-
"""应用工坊 HTML/JS 静态预览服务器，只绑定 127.0.0.1。"""
from __future__ import annotations

import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


def main():
    root = Path(os.environ.get("XIAOMOXING_APP_ROOT") or Path.cwd()).resolve()
    port = int(os.environ.get("XIAOMOXING_APP_PORT") or 0)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            print("[static] " + (fmt % args), flush=True)

        def do_GET(self):
            if (self.headers.get("Host") or "").split(":")[0].lower() not in ("127.0.0.1", "localhost"):
                self.send_error(400); return
            path = unquote(urlsplit(self.path).path)
            if path in ("", "/"):
                path = "/index.html"
            try:
                target = (root / path.lstrip("/")).resolve()
                target.relative_to(root)
            except (OSError, ValueError):
                self.send_error(403); return
            rel_parts = target.relative_to(root).parts
            blocked_dirs = {"__pycache__", "node_modules", ".venv", ".git"}
            blocked_suffixes = {".py", ".log", ".pem", ".key", ".env",
                                ".pyc", ".pyo", ".sqlite", ".sqlite3"}
            sensitive_name = any(word in target.name.lower() for word in (
                "credential", "secret", "token", "password"))
            if (not target.is_file()
                    or any(part.startswith(".") or part in blocked_dirs for part in rel_parts)
                    or target.name.lower() == "app.json" or sensitive_name
                    or target.suffix.lower() in blocked_suffixes):
                self.send_error(404); return
            content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type in ("application/javascript", "image/svg+xml", "application/json"):
                content_type += "; charset=utf-8"
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_HEAD(self):
            self.do_GET()

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(f"[static] {root} -> http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
