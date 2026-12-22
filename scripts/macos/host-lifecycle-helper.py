#!/usr/bin/env python3
"""Allowlist bridge on 127.0.0.1:3999 for Scale-to-Zero native macOS services."""

from __future__ import annotations

import hmac
import json
import os
import signal
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
PORT = int(os.environ.get("HOST_HELPER_PORT", "3999"))
TOKEN = os.environ.get("HOST_HELPER_TOKEN", "")
WORKSPACE_ROOT = Path(__file__).resolve().parents[3]

# Strictly allowlisted native macOS services (no arbitrary shell execution)
ALLOWLIST: dict[str, dict[str, Any]] = {
    "vaudio": {
        "cwd": str(WORKSPACE_ROOT / "Vaudio" / "VidBee"),
        "cmd": ["pnpm", "start:headless"],
    },
    "voicestudio": {
        "cwd": str(WORKSPACE_ROOT / "voicestudio"),
        "cmd": [
            str(WORKSPACE_ROOT / "voicestudio" / ".venv" / "bin" / "python3"),
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "3900",
        ],
    },
    "openreel": {
        "cwd": str(WORKSPACE_ROOT / "openreel"),
        "cmd": ["pnpm", "dev"],
    },
}

PROCESSES: dict[str, subprocess.Popen[bytes]] = {}


def _authorized(headers: Any) -> bool:
    if not TOKEN:
        return False
    auth = headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return False
    return hmac.compare_digest(auth[7:].strip(), TOKEN)


class HelperHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "services": list(ALLOWLIST.keys())})
            return
        if not _authorized(self.headers):
            self._send_json(401, {"error": "unauthorized"})
            return
        if self.path == "/status":
            state = {
                name: ("running" if (proc := PROCESSES.get(name)) and proc.poll() is None else "stopped")
                for name in ALLOWLIST
            }
            self._send_json(200, {"services": state})
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if not _authorized(self.headers):
            self._send_json(401, {"error": "unauthorized"})
            return
        parts = [p for p in self.path.split("/") if p]
        if len(parts) != 3 or parts[0] != "services" or parts[2] not in {"start", "stop"}:
            self._send_json(404, {"error": "invalid_endpoint"})
            return

        service, action = parts[1], parts[2]
        if service not in ALLOWLIST:
            self._send_json(403, {"error": "service_not_allowlisted"})
            return

        if action == "start":
            proc = PROCESSES.get(service)
            if proc and proc.poll() is None:
                self._send_json(200, {"service": service, "status": "already_running", "pid": proc.pid})
                return
            spec = ALLOWLIST[service]
            proc = subprocess.Popen(spec["cmd"], cwd=spec["cwd"], start_new_session=True)
            PROCESSES[service] = proc
            self._send_json(200, {"service": service, "status": "starting", "pid": proc.pid})
            return

        proc = PROCESSES.get(service)
        if not proc or proc.poll() is not None:
            PROCESSES.pop(service, None)
            self._send_json(200, {"service": service, "status": "already_stopped"})
            return
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        self._send_json(200, {"service": service, "status": "stopping", "pid": proc.pid})


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("HOST_HELPER_TOKEN must be set before starting host-lifecycle-helper.py")
    server = ThreadingHTTPServer((HOST, PORT), HelperHandler)
    print(f"Host Lifecycle Helper listening on http://{HOST}:{PORT}")
    server.serve_forever()
