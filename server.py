# -*- coding: utf-8 -*-
"""
Local localhost-only web app server for Antigravity-Checker.
Binds strictly to 127.0.0.1 on an ephemeral port, opens a dedicated Edge/Chrome app window,
and automatically exits when the window closes (zero lingering background processes).
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import pathlib
import socketserver
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from typing import Any

import checks

APP_DIR = pathlib.Path(__file__).resolve().parent
INDEX_HTML = APP_DIR / "index.html"
EDGE_PROFILE_DIR = APP_DIR / ".app_window_profile"

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008


class AppState:
    def __init__(self, auto_exit: bool = True) -> None:
        self.auto_exit = auto_exit
        self.client_seen = False
        self.last_heartbeat = time.time()
        self.shutdown_requested = False
        self.lock = threading.Lock()

    def touch(self) -> None:
        with self.lock:
            self.client_seen = True
            self.last_heartbeat = time.time()

    def request_shutdown(self) -> None:
        with self.lock:
            self.shutdown_requested = True


def _find_app_browser() -> pathlib.Path | None:
    candidates = [
        pathlib.Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft"
        / "Edge"
        / "Application"
        / "msedge.exe",
        pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Microsoft"
        / "Edge"
        / "Application"
        / "msedge.exe",
        pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _launch_detached_exe(exe_path: pathlib.Path | None, label: str = "程序") -> tuple[bool, str]:
    if not exe_path or not exe_path.exists():
        return False, f"未找到 {label} 可执行文件，可在 config.json 中手动指定路径。"
    try:
        os.startfile(str(exe_path))  # type: ignore[attr-defined]
        return True, f"已启动 {exe_path.name}"
    except Exception as exc:
        try:
            subprocess.Popen(
                [str(exe_path)],
                cwd=str(exe_path.parent),
                creationflags=DETACHED_PROCESS,
                close_fds=True,
            )
            return True, f"已启动 {exe_path.name}"
        except Exception as exc2:
            return False, f"启动失败：{exc} / {exc2}"


def make_handler(state: AppState):
    class PreflightHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                state.touch()
                if not INDEX_HTML.exists():
                    self._send_json(500, {"error": "index.html missing"})
                    return
                raw = INDEX_HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/api/ping":
                state.touch()
                self._send_json(200, {"ok": True})
                return

            if path == "/api/check":
                state.touch()
                report = checks.run_all_checks()
                self._send_json(200, report)
                return

            if path == "/api/check/stream":
                state.touch()
                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()

                write_lock = threading.Lock()

                def send_event(event: str, data: dict[str, Any]) -> None:
                    msg = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
                    with write_lock:
                        try:
                            self.wfile.write(msg)
                            self.wfile.flush()
                        except Exception:
                            pass

                send_event("start", {"total": 7})
                report = checks.run_all_checks(on_item=lambda item: send_event("item", item))
                send_event("complete", report)
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            length = int(self.headers.get("Content-Length", "0") or 0)
            body: dict[str, Any] = {}
            if length > 0:
                try:
                    body = json.loads(self.rfile.read(length).decode("utf-8", errors="ignore"))
                except Exception:
                    body = {}

            if path == "/api/heartbeat":
                state.touch()
                self._send_json(200, {"ok": True})
                return

            if path == "/api/launch":
                state.touch()
                ok, msg = _launch_detached_exe(checks.find_antigravity_exe(), "Antigravity")
                self._send_json(200 if ok else 500, {"ok": ok, "message": msg})
                if ok and body.get("close_after", True):
                    threading.Timer(1.2, state.request_shutdown).start()
                return

            if path in ("/api/open-proxy", "/api/open-cutecloud"):
                state.touch()
                env = checks.detect_proxy_environment()
                ok, msg = _launch_detached_exe(env.get("client_exe"), env["client_name"])
                self._send_json(200 if ok else 500, {"ok": ok, "message": msg, "client": env["client_name"]})
                return

            if path == "/api/shutdown":
                self._send_json(200, {"ok": True})
                threading.Timer(0.2, state.request_shutdown).start()
                return

            self._send_json(404, {"error": "Not found"})

    return PreflightHandler


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity-Checker Pre-Flight Visual Checker")
    parser.add_argument("--no-browser", action="store_true", help="Run server only without opening browser window")
    parser.add_argument("--port", type=int, default=0, help="Port to bind on 127.0.0.1 (0 = auto)")
    args = parser.parse_args()

    state = AppState(auto_exit=not args.no_browser)
    httpd = ThreadedHTTPServer(("127.0.0.1", args.port), make_handler(state))
    port = httpd.server_address[1]
    url = f"http://127.0.0.1:{port}/"

    if args.no_browser:
        print(f"READY {url}", flush=True)

    browser_proc = None
    if not args.no_browser:
        browser = _find_app_browser()
        if browser:
            EDGE_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
            browser_proc = subprocess.Popen(
                [
                    str(browser),
                    f"--app={url}",
                    "--window-size=1020,800",
                    f"--user-data-dir={EDGE_PROFILE_DIR}",
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
                creationflags=CREATE_NO_WINDOW,
            )
        else:
            webbrowser.open(url)

    def watchdog() -> None:
        start_time = time.time()
        while True:
            time.sleep(0.5)
            with state.lock:
                if state.shutdown_requested:
                    break
                if state.auto_exit:
                    now = time.time()
                    if browser_proc is not None and browser_proc.poll() is not None and (now - start_time) > 2.5:
                        break
                    if state.client_seen and (now - state.last_heartbeat) > 8.0:
                        break
                    if not state.client_seen and (now - start_time) > 30.0:
                        break
        try:
            httpd.shutdown()
        except Exception:
            pass

    threading.Thread(target=watchdog, daemon=True).start()

    try:
        httpd.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            httpd.server_close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
