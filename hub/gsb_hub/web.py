"""HTTP server (standard library): JSON API, Server-Sent Events for live state, static pages.

  GET  /api/health                 {"ok": true, "version": ...}
  GET  /api/state?role=show|host   one snapshot (host needs login)
  GET  /api/events?role=show|host  text/event-stream: a full snapshot after every change
  POST /api/cmd   {"cmd": "...", "args": {...}}   (needs login, or the box itself = loopback)
  POST /api/login {"password": "..."}  -> session cookie;  POST /api/logout
  GET  /api/whoami, /api/quizzes, /api/settings, /api/commands
  Quiz editor (login needed): GET /api/quiz?id=, GET /api/quiz/export?id= (.zip), POST /api/quiz/save {id?, quiz},
  POST /api/quiz/delete {id} (to <data>/trash), POST /api/quiz/media?id=&name= and /api/quiz/import (raw file
  bodies with the X-GSB-Upload: 1 header)
  The box (login needed): GET /api/system (version, update status), POST /api/system/update {} (newest release;
  the updater service on the box does the work, see pi/gsb_pi/updater.py), POST /api/system/power
  {action: "poweroff" | "reboot"} (drops a request file; gsb-power.service does it as root)
  Optional AI quiz maker (login needed): GET /api/ai (has_key, hint, model; never the key), POST /api/ai/key {key},
  /api/ai/key/remove {}, /api/ai/model {model} (these three need a real login session), /api/ai/make
  {topic, count, rounds, types, level, language, specials} -> {quiz draft, errors, warnings, count} (see aiquiz.py)
  GET  /<path>                     files from the web folder (show / host / editor pages, themes)

Trust: the show page and keyboard run on the box itself (127.0.0.1), so loopback is trusted.
Everyone else (the host's phone) logs in with the host password. POSTs must be JSON (stops form-based CSRF);
the session cookie is HttpOnly + SameSite=Strict.
"""
from __future__ import annotations

import json
import mimetypes
import os
import queue
import threading
from email.utils import formatdate, parsedate_to_datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from . import VERSION
from . import aiquiz
from . import commands as commands_mod
from . import quiz as quiz_mod
from . import quizstore
from . import settings as settings_mod
from . import system
from .commands import CommandError

COOKIE = "gsb_session"
MAX_BODY = 2 * 1024 * 1024            # JSON bodies (a big quiz.json from the editor fits)
MAX_UPLOAD = 200 * 1024 * 1024        # a quiz .zip
SSE_KEEPALIVE_S = 15
# fixed types (the OS's own table can be wrong, e.g. .js as text/plain on some Windows PCs)
TYPES = {".html": "text/html", ".css": "text/css", ".js": "application/javascript", ".json": "application/json",
         ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".webp": "image/webp", ".gif": "image/gif", ".ttf": "font/ttf", ".woff2": "font/woff2",
         ".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".txt": "text/plain"}


class HubServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, hub, auth, trust_loopback: bool = True):
        self.hub = hub
        self.auth = auth
        self.trust_loopback = trust_loopback
        self.closing = threading.Event()
        super().__init__(addr, Handler)

    def shutdown(self):
        self.closing.set()
        super().shutdown()

    def handle_error(self, request, client_address):
        # a browser that closes the connection mid-answer (page left, phone asleep) is normal: no traceback
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: HubServer
    protocol_version = "HTTP/1.1"
    server_version = "GSBHub/" + VERSION

    def log_message(self, fmt, *args):     # quiet: no console spam on the Pi
        pass

    # --- helpers ------------------------------------------------------------------
    def _client(self) -> str:
        return self.client_address[0]

    def _token(self):
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        c = cookies.SimpleCookie()
        try:
            c.load(raw)
        except cookies.CookieError:
            return None
        m = c.get(COOKIE)
        return m.value if m else None

    def _is_local(self) -> bool:
        return self.server.trust_loopback and self._client() in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _is_host(self) -> bool:
        return self._is_local() or self.server.auth.valid(self._token())

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None, cache: str = "no-store"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj, extra: dict | None = None):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", extra)

    def _body(self):
        # Always consume the body first, so a refused request can't leave bytes on a keep-alive connection.
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_BODY:
            self.close_connection = True
            raise CommandError("request too large")
        raw = self.rfile.read(n) if n else b"{}"
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise CommandError("send JSON (Content-Type: application/json)")
        try:
            obj = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise CommandError("bad JSON")
        if not isinstance(obj, dict):
            raise CommandError("JSON body must be an object")
        return obj

    def _role(self, qs) -> str:
        role = (qs.get("role") or ["show"])[0]
        return role if role in ("show", "host") else "show"

    # --- GET ---------------------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        hub = self.server.hub
        p = url.path
        try:
            if p == "/api/health":
                return self._json(200, {"ok": True, "version": VERSION})
            if p == "/api/whoami":
                return self._json(200, {"host": self._is_host(), "local": self._is_local()})
            if p == "/api/state":
                role = self._role(qs)
                if role == "host" and not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                return self._json(200, hub.snapshot(role))
            if p == "/api/events":
                return self._sse(self._role(qs))
            if p == "/api/system":
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                return self._json(200, system.info())
            if p == "/api/ai":
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                return self._json(200, self._keys().info())
            if p == "/api/settings":
                return self._json(200, settings_mod.table())
            if p == "/api/commands":
                return self._json(200, commands_mod.table())
            if p == "/api/quizzes":
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                return self._json(200, {"quizzes": hub.list_quizzes(), "saved_game": hub.has_save()})
            if p.startswith("/media/"):
                return self._media(p)
            if p in ("/api/quiz", "/api/quiz/export"):
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                qid = (qs.get("id") or [""])[0]
                if p == "/api/quiz":
                    return self._json(200, quizstore.read(hub.quiz_dir, qid))
                body = quizstore.export_zip(hub.quiz_dir, qid)
                return self._send(200, body, "application/zip",
                                  {"Content-Disposition": f'attachment; filename="{qid}.zip"'})
            return self._static(p)
        except quizstore.StoreError as e:
            return self._json(400, {"ok": False, "error": str(e)})
        except TimeoutError:
            return self._json(503, {"ok": False, "error": "The hub is busy. Try again."})

    def _sse(self, role: str):
        if role == "host" and not self._is_host():
            return self._json(401, {"ok": False, "error": "Please log in again."})
        hub = self.server.hub
        sq = hub.subscribe(role)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(b"retry: 1000\n\n")
            self.wfile.flush()
            while not self.server.closing.is_set():
                try:
                    snap = sq.get(timeout=SSE_KEEPALIVE_S)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                if snap is None:
                    break
                data = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
                self.wfile.write(f"event: state\ndata: {data}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            hub.unsubscribe(sq)

    def _media(self, path: str):
        """/media/<quiz id>/<file inside that quiz folder> (pictures and sounds of questions)."""
        parts = unquote(path).replace("\\", "/").split("/", 3)
        # only the quiz's media/ folder: quiz.json (with the answers) is never served here
        if len(parts) < 4 or not quiz_mod.valid_id(parts[2]) or not parts[3].startswith("media/"):
            return self._json(404, {"ok": False, "error": "not found"})
        # sandbox: an uploaded SVG opened directly can't run scripts on this site
        return self._file(os.path.join(self.server.hub.quiz_dir, parts[2], "media"), parts[3][len("media/"):],
                          {"Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"})

    def _static(self, path: str):
        rel = unquote(path).replace("\\", "/").lstrip("/") or "index.html"
        return self._file(self.server.hub.web_dir, rel)

    def _file(self, root: str, rel: str, extra: dict | None = None):
        web = os.path.realpath(root)
        if "\x00" in rel:
            return self._json(404, {"ok": False, "error": "not found"})
        if rel.endswith("/"):
            rel += "index.html"
        full = os.path.realpath(os.path.join(web, *rel.split("/")))
        if os.path.isdir(full) and not rel.endswith("index.html") and (full == web or full.startswith(web + os.sep)):
            # pages use relative links (so they also open from a folder on a PC): /host -> /host/
            return self._send(301, b"", "text/plain", {"Location": "/" + rel.strip("/") + "/"})
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        if not (full == web or full.startswith(web + os.sep)) or not os.path.isfile(full):
            if rel == "index.html":
                return self._send(200, b"Gettic's Game Show hub is running. Pages come in a later step.\n",
                                  "text/plain; charset=utf-8")
            return self._json(404, {"ok": False, "error": "not found"})
        ext = os.path.splitext(full)[1].lower()
        ctype = TYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        # pages, themes, fonts and media: the browser keeps a copy but asks every time ("no-cache"); an unchanged
        # file is answered with a body-less 304, so a Pi 3 doesn't send the same fonts and pictures again and again
        st = os.stat(full)
        etag = f'"{st.st_size:x}-{st.st_mtime_ns:x}"'
        validators = {"ETag": etag, "Last-Modified": formatdate(st.st_mtime, usegmt=True)}
        if self._not_modified(etag, st.st_mtime):
            self.send_response(304)
            self.send_header("Cache-Control", "no-cache")
            for k, v in dict(validators, **(extra or {})).items():
                self.send_header(k, v)
            self.end_headers()
            return
        with open(full, "rb") as f:
            body = f.read()
        self._send(200, body, ctype, dict(validators, **(extra or {})), cache="no-cache")

    def _not_modified(self, etag: str, mtime: float) -> bool:
        inm = self.headers.get("If-None-Match")
        if inm is not None:            # the ETag wins when both are sent
            tags = [x.strip().removeprefix("W/") for x in inm.split(",")]
            return etag in tags or "*" in tags
        ims = self.headers.get("If-Modified-Since")
        if ims:
            try:
                return int(mtime) <= int(parsedate_to_datetime(ims).timestamp())
            except (TypeError, ValueError, IndexError, OverflowError):
                return False
        return False

    # --- POST --------------------------------------------------------------------
    def do_POST(self):
        url = urlparse(self.path)
        p = url.path
        if p in ("/api/quiz/media", "/api/quiz/import"):
            return self._upload(p, parse_qs(url.query))
        try:
            body = self._body()
            if p == "/api/login":
                return self._login(body)
            if p == "/api/logout":
                self.server.auth.logout(self._token())
                return self._json(200, {"ok": True},
                                  {"Set-Cookie": f"{COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"})
            if p == "/api/cmd":
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                cmd = body.get("cmd")
                args = body.get("args") or {}
                if not isinstance(cmd, str) or not isinstance(args, dict):
                    raise CommandError("need 'cmd' (text) and 'args' (object)")
                source = "box" if self._is_local() else "host"
                return self._json(200, self.server.hub.command(cmd, args, source))
            if p == "/api/system/update":
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                try:
                    return self._json(200, dict(system.request_update(), ok=True))
                except RuntimeError as e:
                    raise CommandError(str(e))
            if p == "/api/system/power":
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                action = body.get("action") if isinstance(body, dict) else None
                try:
                    return self._json(200, dict(system.request_power(str(action)), ok=True))
                except RuntimeError as e:
                    raise CommandError(str(e))
            if p.startswith("/api/ai/"):
                return self._ai(p, body)
            if p in ("/api/quiz/save", "/api/quiz/delete"):
                if not self._is_host():
                    return self._json(401, {"ok": False, "error": "Please log in again."})
                hub = self.server.hub
                qid = body.get("id")
                if qid is not None and not quiz_mod.valid_id(qid):
                    raise CommandError("That quiz can't be found.")
                if p == "/api/quiz/save":
                    return self._json(200, dict(quizstore.save(hub.quiz_dir, qid, body.get("quiz")), ok=True))
                loaded = (hub.snapshot("show").get("quiz") or {}).get("id")
                if qid == loaded:
                    raise CommandError("this quiz is loaded on the show; load another quiz first")
                quizstore.delete(hub.quiz_dir, os.path.join(hub.data_dir, "trash"), qid)
                return self._json(200, {"ok": True})
            return self._json(404, {"ok": False, "error": "not found"})
        except quizstore.StoreError as e:
            return self._json(400, {"ok": False, "error": str(e)})
        except CommandError as e:
            return self._json(400, {"ok": False, "error": str(e)})
        except TimeoutError:
            return self._json(503, {"ok": False, "error": "The hub is busy. Try again."})

    def _keys(self):
        return aiquiz.KeyStore(self.server.hub.config_dir)

    def _ai(self, p: str, body: dict):
        """Optional AI quiz maker. Changing the key needs a real login (not just being the box itself);
        no answer ever contains the key, only info() with a short hint."""
        if not self._is_host():
            return self._json(401, {"ok": False, "error": "Please log in again."})
        keys = self._keys()
        try:
            if p in ("/api/ai/key", "/api/ai/key/remove", "/api/ai/model"):
                if not self.server.auth.valid(self._token()):
                    return self._json(401, {"ok": False, "error": "log in with the host password to change this"})
                if p == "/api/ai/key":
                    return self._json(200, dict(keys.set_key(body.get("key")), ok=True))
                if p == "/api/ai/model":
                    return self._json(200, dict(keys.set_model(body.get("model")), ok=True))
                return self._json(200, dict(keys.remove_key(), ok=True))
            if p == "/api/ai/make":
                return self._json(200, dict(aiquiz.make(keys, body), ok=True))
        except aiquiz.AIError as e:
            return self._json(400, {"ok": False, "error": keys.scrub(str(e))})
        return self._json(404, {"ok": False, "error": "not found"})

    def _upload(self, p: str, qs):
        """Raw file bodies (pictures, sounds, quiz .zip). Needs the X-GSB-Upload header: a page on another site
        can't add it without the browser asking this server first (and it never says yes), so no CSRF."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        limit = quizstore.MAX_MEDIA if p == "/api/quiz/media" else MAX_UPLOAD
        # refuse before reading the body (and close the connection, as the body is left unread)
        if self.headers.get("X-GSB-Upload") != "1":
            self.close_connection = True
            return self._json(400, {"ok": False, "error": "Upload failed. Reload the page and try again."})
        if not self._is_host():
            self.close_connection = True
            return self._json(401, {"ok": False, "error": "Please log in again."})
        if n <= 0 or n > limit:
            self.close_connection = True
            return self._json(413 if n > 0 else 400, {"ok": False, "error": "file too large" if n > 0 else "empty file"})
        raw = self.rfile.read(n)
        hub = self.server.hub
        try:
            if p == "/api/quiz/media":
                path = quizstore.save_media(hub.quiz_dir, (qs.get("id") or [""])[0], (qs.get("name") or [""])[0], raw)
                return self._json(200, {"ok": True, "path": path})
            return self._json(200, dict(quizstore.import_zip(hub.quiz_dir, raw), ok=True))
        except quizstore.StoreError as e:
            return self._json(400, {"ok": False, "error": str(e)})

    def _login(self, body):
        auth = self.server.auth
        if auth.blocked(self._client()):
            return self._json(429, {"ok": False, "error": "too many wrong tries, wait 30 seconds"})
        token = auth.login(body.get("password"), self._client())
        if not token:
            return self._json(401, {"ok": False, "error": "wrong password"})
        return self._json(200, {"ok": True},
                          {"Set-Cookie": f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200"})


def serve(hub, auth, bind: str = "0.0.0.0", port: int = 8080, trust_loopback: bool = True) -> HubServer:
    srv = HubServer((bind, port), hub, auth, trust_loopback)
    t = threading.Thread(target=srv.serve_forever, name="http", daemon=True)
    t.start()
    return srv
