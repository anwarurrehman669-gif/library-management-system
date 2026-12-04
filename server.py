"""
PRESENTATION / API LAYER (Layer 1)
----------------------------------
A small web server (Python standard library only, nothing to install).
  - Serves the website files from the "public" folder (HTML, CSS, JS).
  - Gives a JSON API under /api/... that the pages call.
It only handles HTTP. All rules are in app/services.py (business layer).

Run:   python server.py            (http://localhost:8000)
       PORT=80 python3 server.py   (on the AWS EC2 server)
"""
import json
import mimetypes
import os
import re
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from app import database, services
from app.services import ServiceError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
COOKIE = "lms_session"


class Handler(BaseHTTPRequestHandler):
    server_version = "LibraryServer/1.0"

    # ----- small helpers -----
    def _token(self):
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return jar[COOKIE].value if COOKIE in jar else None

    def _json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 100_000:
            raise ServiceError("Request too large.", 413)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            raise ServiceError("Invalid JSON.")

    def _send_json(self, status, data, set_cookie=None):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if set_cookie is not None:
            self.send_header("Set-Cookie", set_cookie)
        self.end_headers()
        self.wfile.write(body)

    def _session_cookie(self, token, max_age=7 * 24 * 3600):
        return f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}"

    def _require(self, role=None):
        user = services.current_user(self._token())
        if user is None:
            raise ServiceError("Please log in first.", 401)
        if role and user["role"] != role:
            raise ServiceError("You are not allowed to do this.", 403)
        return user

    # ----- HTTP verbs -----
    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _dispatch(self, method):
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            try:
                self._api(method, url.path, parse_qs(url.query))
            except ServiceError as e:
                self._send_json(e.status, {"error": str(e)})
            except Exception as e:  # never crash the server
                self.log_error("API error: %r", e)
                self._send_json(500, {"error": "Server error. Please try again."})
        elif method == "GET":
            self._static(url.path)
        else:
            self._send_json(405, {"error": "Method not allowed"})

    # ----- API routes -----
    def _api(self, method, path, query):
        q = (query.get("q") or [""])[0]

        if path == "/api/health" and method == "GET":
            return self._send_json(200, {"status": "ok"})

        if path == "/api/register" and method == "POST":
            token, user = services.register(self._json_body())
            return self._send_json(201, {"user": user}, self._session_cookie(token))

        if path == "/api/login" and method == "POST":
            data = self._json_body()
            role = "admin" if data.get("role") == "admin" else "student"
            token, user = services.login(data, role)
            return self._send_json(200, {"user": user}, self._session_cookie(token))

        if path == "/api/logout" and method == "POST":
            services.logout(self._token())
            return self._send_json(200, {"ok": True}, self._session_cookie("", 0))

        if path == "/api/me" and method == "GET":
            user = services.current_user(self._token())
            return self._send_json(200, {"user": services.public_user(user)})

        if path == "/api/books" and method == "GET":
            self._require()
            return self._send_json(200, {"books": services.list_books(q)})

        if path == "/api/books" and method == "POST":
            self._require("admin")
            return self._send_json(201, {"book": services.add_book(self._json_body())})

        m = re.fullmatch(r"/api/books/(\d+)", path)
        if m and method == "DELETE":
            self._require("admin")
            services.delete_book(int(m.group(1)))
            return self._send_json(200, {"ok": True})

        if path == "/api/students" and method == "GET":
            self._require("admin")
            return self._send_json(200, {"students": services.list_students(q)})

        if path == "/api/stats" and method == "GET":
            self._require("admin")
            return self._send_json(200, services.stats())

        if path == "/api/issues" and method == "GET":
            user = self._require()
            return self._send_json(200, {"issues": services.list_issues(user)})

        if path == "/api/issues" and method == "POST":
            user = self._require("student")
            book_id = int(self._json_body().get("book_id") or 0)
            return self._send_json(201, {"issue": services.issue_book(user, book_id)})

        m = re.fullmatch(r"/api/issues/(\d+)/return", path)
        if m and method == "POST":
            user = self._require()
            return self._send_json(200, {"issue": services.return_book(user, int(m.group(1)))})

        raise ServiceError("Not found.", 404)

    # ----- static website files -----
    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.realpath(os.path.join(PUBLIC_DIR, path.lstrip("/")))
        if not full.startswith(os.path.realpath(PUBLIC_DIR) + os.sep) or not os.path.isfile(full):
            full = os.path.join(PUBLIC_DIR, "404.html")
            status = 404
        else:
            status = 200
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            body = f.read()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    database.init_db(services.seed)
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Library Management System running on http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
