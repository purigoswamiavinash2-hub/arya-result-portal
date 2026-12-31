"""
Secured Local Web Server for Arya College Result Portal
-------------------------------------------------------
Separates the public Student Portal (index.html) from the login-protected
Admin / Programmer Portal (admin.html) using Python standard library only.

Run:
    python server.py
Student Portal : http://127.0.0.1:8000/
Admin Portal   : http://127.0.0.1:8000/admin
Default Admin  : admin / arya@2026  (change inside Admin Portal or CLI menu)
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import webbrowser
from http import cookies
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import result_management as rm

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
STATIC_DIR = Path(__file__).resolve().parent
ADMIN_CONFIG_FILE = STATIC_DIR / "admin_config.json"

DEFAULT_ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
DEFAULT_ADMIN_PASS = os.environ.get("ADMIN_PASS", "arya@2026")
SESSION_COOKIE = "arya_admin_session"
SESSION_TTL_SECONDS = 12 * 3600
PBKDF2_ITERATIONS = 120_000

# Only allow serving safe public frontend files statically
ALLOWED_STATIC_FILES = {
    "/index.html",
    "/admin.html",
    "/favicon.ico",
}

# Active in-memory sessions: token -> {"username": str, "expires_at": float}
_sessions: dict[str, dict[str, Any]] = {}
_sessions_lock = threading.Lock()


def _hash_password(password: str, salt_hex: str) -> str:
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        PBKDF2_ITERATIONS,
    )
    return dk.hex()


def ensure_admin_config() -> dict[str, str]:
    """Create admin_config.json with salted PBKDF2-SHA256 hash if missing."""
    if ADMIN_CONFIG_FILE.exists():
        try:
            data = json.loads(ADMIN_CONFIG_FILE.read_text(encoding="utf-8"))
            if all(k in data for k in ("username", "salt", "password_hash")):
                return data
        except (json.JSONDecodeError, OSError):
            pass

    return set_admin_credentials(DEFAULT_ADMIN_USER, DEFAULT_ADMIN_PASS)


def set_admin_credentials(username: str, password: str) -> dict[str, str]:
    clean_user = username.strip()
    if not clean_user:
        raise ValueError("Username cannot be empty.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")

    salt_hex = secrets.token_hex(16)
    cfg = {
        "username": clean_user,
        "salt": salt_hex,
        "password_hash": _hash_password(password, salt_hex),
    }
    tmp = ADMIN_CONFIG_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    tmp.replace(ADMIN_CONFIG_FILE)
    return cfg


def verify_admin_credentials(username: str, password: str) -> bool:
    cfg = ensure_admin_config()
    user_ok = hmac.compare_digest(username.strip().lower(), cfg["username"].lower())
    computed = _hash_password(password, cfg["salt"])
    pass_ok = hmac.compare_digest(computed, cfg["password_hash"])
    return user_ok and pass_ok


def create_session(username: str) -> str:
    token = secrets.token_urlsafe(32)
    with _sessions_lock:
        now = time.time()
        # Opportunistically clean expired sessions
        expired = [k for k, v in _sessions.items() if v["expires_at"] < now]
        for k in expired:
            del _sessions[k]
        _sessions[token] = {"username": username, "expires_at": now + SESSION_TTL_SECONDS}
    return token


def get_session(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    with _sessions_lock:
        session = _sessions.get(token)
        if not session:
            return None
        if session["expires_at"] < time.time():
            del _sessions[token]
            return None
        return session


def delete_session(token: str | None) -> None:
    if not token:
        return
    with _sessions_lock:
        _sessions.pop(token, None)


def clear_all_sessions() -> None:
    with _sessions_lock:
        _sessions.clear()


class PortalHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def _send_json(
        self,
        payload: Any,
        status: int = 200,
        extra_headers: list[tuple[str, str]] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw) if raw else {}
        except (ValueError, UnicodeDecodeError):
            return None

    def _cookie_header(self, token: str, max_age: int) -> str:
        proto = self.headers.get("X-Forwarded-Proto", "").lower()
        secure_flag = "; Secure" if proto == "https" else ""
        return f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}{secure_flag}"

    def _extract_token(self) -> str | None:
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[7:].strip() or None
        cookie_hdr = self.headers.get("Cookie", "")
        if cookie_hdr:
            jar = cookies.SimpleCookie()
            try:
                jar.load(cookie_hdr)
                if SESSION_COOKIE in jar:
                    return jar[SESSION_COOKIE].value
            except cookies.CookieError:
                return None
        return None

    def _require_admin(self) -> dict[str, Any] | None:
        session = get_session(self._extract_token())
        if not session:
            self._send_json({"error": "Authentication required"}, status=401)
            return None
        return session

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        # --- Public API ---
        if path == "/api/health":
            self._send_json({"ok": True, "mode": "python-live-sync"})
            return

        if path == "/api/stats":
            students = rm.load_students(create_demo_if_missing=False)
            total = len(students)
            passed = sum(1 for s in students if s.get("status") == "Pass")
            failed = total - passed
            pass_rate = round((passed / total) * 100, 1) if total else 0.0
            self._send_json({
                "total": total,
                "passed": passed,
                "failed": failed,
                "pass_rate": pass_rate,
            })
            return

        if path == "/api/result":
            qs = parse_qs(parsed.query)
            roll_query = (qs.get("roll") or qs.get("q") or [""])[0].strip().lower()
            if not roll_query:
                self._send_json({"error": "Roll number is required."}, status=400)
                return

            students = rm.load_students(create_demo_if_missing=False)
            match = next((s for s in students if s["roll"].lower() == roll_query), None)
            if not match:
                self._send_json({"error": "No result found for this Roll Number."}, status=404)
                return
            self._send_json({"student": match})
            return

        # --- Protected Admin API ---
        if path == "/api/admin/me":
            session = get_session(self._extract_token())
            if not session:
                self._send_json({"authenticated": False})
                return
            self._send_json({"authenticated": True, "username": session["username"]})
            return

        if path == "/api/admin/students":
            if not self._require_admin():
                return
            students = rm.load_students(create_demo_if_missing=False)
            self._send_json({"students": students})
            return

        if path == "/api/admin/export-txt":
            if not self._require_admin():
                return
            students = rm.load_students(create_demo_if_missing=False)
            rm.export_txt(students)
            text = rm.TXT_FILE.read_text(encoding="utf-8") if rm.TXT_FILE.exists() else ""
            data = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="student_results.txt"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return

        # --- Clean Static Page Routing (Block direct data/source file access!) ---
        if path == "/":
            path = "/index.html"
        elif path in ("/admin", "/admin/"):
            path = "/admin.html"

        if path not in ALLOWED_STATIC_FILES:
            self._send_json({"error": "Forbidden or not found"}, status=404)
            return

        self.path = path
        super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/admin/login":
            body = self._read_json_body()
            if not isinstance(body, dict):
                self._send_json({"error": "Invalid JSON body"}, status=400)
                return
            username = str(body.get("username", ""))
            password = str(body.get("password", ""))
            if not verify_admin_credentials(username, password):
                self._send_json({"error": "Invalid username or password."}, status=401)
                return
            cfg = ensure_admin_config()
            token = create_session(cfg["username"])
            cookie_val = self._cookie_header(token, SESSION_TTL_SECONDS)
            self._send_json(
                {"ok": True, "username": cfg["username"]},
                extra_headers=[("Set-Cookie", cookie_val)],
            )
            return

        if path == "/api/admin/logout":
            delete_session(self._extract_token())
            cookie_val = self._cookie_header("", 0)
            self._send_json({"ok": True}, extra_headers=[("Set-Cookie", cookie_val)])
            return

        if path == "/api/admin/change-password":
            session = self._require_admin()
            if not session:
                return
            body = self._read_json_body()
            if not isinstance(body, dict):
                self._send_json({"error": "Invalid JSON body"}, status=400)
                return
            current_pw = str(body.get("current_password", ""))
            new_pw = str(body.get("new_password", ""))
            if not verify_admin_credentials(session["username"], current_pw):
                self._send_json({"error": "Current password is incorrect."}, status=403)
                return
            try:
                set_admin_credentials(session["username"], new_pw)
            except ValueError as err:
                self._send_json({"error": str(err)}, status=400)
                return
            clear_all_sessions()
            new_token = create_session(session["username"])
            cookie_val = self._cookie_header(new_token, SESSION_TTL_SECONDS)
            self._send_json(
                {"ok": True, "message": "Password updated successfully."},
                extra_headers=[("Set-Cookie", cookie_val)],
            )
            return

        if path == "/api/admin/students":
            if not self._require_admin():
                return
            body = self._read_json_body()
            if body is None:
                self._send_json({"error": "Invalid JSON body"}, status=400)
                return
            items = body.get("students") if isinstance(body, dict) else body
            if not isinstance(items, list):
                self._send_json({"error": "Expected a list of students."}, status=400)
                return
            try:
                rm.save_students(items, sync_txt=True)
                saved = rm.load_students(create_demo_if_missing=False)
            except ValueError as err:
                self._send_json({"error": str(err)}, status=400)
                return
            self._send_json({"ok": True, "students": saved})
            return

        self._send_json({"error": "Not found"}, status=404)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[HTTP] {self.address_string()} - {format % args}")


def run_server(port: int = PORT, open_browser: bool | None = None) -> None:
    rm.load_students(create_demo_if_missing=True)
    cfg = ensure_admin_config()
    httpd = ThreadingHTTPServer((HOST, port), PortalHandler)
    url = f"http://{HOST}:{port}"
    print("\n" + "=" * 54)
    print("  ARYA COLLEGE OF ENGINEERING — RESULT PORTAL SERVER")
    print("=" * 54)
    print(f"  Student Portal (Public) : {url}/")
    print(f"  Admin Portal (Login)    : {url}/admin")
    print(f"  Admin Username          : {cfg['username']}")
    print("  Direct access to students.json / .py files is BLOCKED.")
    print("  Press Ctrl+C to stop.")
    print("=" * 54 + "\n")

    if open_browser is None:
        open_browser = HOST in ("127.0.0.1", "localhost")

    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    run_server()
