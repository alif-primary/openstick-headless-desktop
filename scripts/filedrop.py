#!/usr/bin/env python3
import os, re, json, hmac, mimetypes, email.parser, urllib.parse, datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
import html as html_mod

DEFAULT_DIR = os.environ.get("FILEDROP_DIR", "/home/user/Transfer")
DEFAULT_PORT = int(os.environ.get("FILEDROP_PORT", "8088"))
MAX_MB = int(os.environ.get("FILEDROP_MAX_MB", "200"))
MAX_BYTES = MAX_MB * 1024 * 1024
TOKEN = os.environ.get("FILEDROP_TOKEN")
os.makedirs(DEFAULT_DIR, exist_ok=True)

def get_token(h):
    tok = None
    q = h.path.split("?", 1)[1] if "?" in h.path else ""
    for p in q.split("&"):
        if not p:
            continue
        if p.startswith("token="):
            tok = urllib.parse.unquote(p[6:])
            break
    if not tok:
        auth = h.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            tok = auth[7:]
    if not tok:
        ck = h.headers.get("Cookie", "")
        for p in ck.split(";"):
            p = p.strip()
            if p.startswith("token="):
                tok = urllib.parse.unquote(p[6:])
                break
    return tok

def token_from_query(h):
    q = h.path.split("?", 1)[1] if "?" in h.path else ""
    for p in q.split("&"):
        if p.startswith("token="):
            return urllib.parse.unquote(p[6:])
    return None

def is_auth(h):
    if not TOKEN:
        return True
    tok = get_token(h)
    if tok and hmac.compare_digest(tok, TOKEN):
        h.authed_token = tok
        return True
    if h.command == "GET":
        b = ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
             "<title>File Drop - Auth</title></head><body>"
             "<h2>Authentication required</h2>"
             "<form method='get' action='/'>Token: <input name='token' type='password' required>"
             "<button type='submit'>Unlock</button></form></body></html>").encode("utf-8")
        h.send_response(200)
        h.send_header("Content-Type","text/html; charset=utf-8")
        h.send_header("Content-Length",str(len(b)))
        h.end_headers()
        h.wfile.write(b)
        return False
    h.send_error(403,"Authentication required")
    return False

def sanitize_fn(name):
    if not name or not name.strip():
        return None
    s = re.sub(r"[\x00-\x1f\x7f/\\\\]", "", name)
    bn = os.path.basename(s)
    if not bn or bn in (".",".."):
        return None
    return bn

def human_size(n):
    for u in ("B","KB","MB","GB","TB"):
        if abs(n) < 1024.0:
            return "%.1f %s" % (n,u)
        n /= 1024.0
    return "%.1f PB" % n

def list_files():
    out = []
    try:
        for fn in sorted(os.listdir(DEFAULT_DIR)):
            fp = os.path.join(DEFAULT_DIR,fn)
            if os.path.isfile(fp):
                st = os.stat(fp)
                out.append((fn, st.st_size, st.st_mtime))
    except OSError:
        pass
    return out

def esc(s):
    return html_mod.escape(s, quote=True)

def get_mime(name):
    return mimetypes.guess_type(name)[0] or "application/octet-stream"

def index_html():
    rows = []
    for fn, sz, mt in list_files():
        t = datetime.datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M")
        qfn = urllib.parse.quote(fn, safe="")
        rows.append(
            "<div class='file'><b>%s</b> <span class='meta'>(%s, %s)</span> "
            "<a href='/download/%s'>download</a> "
            "<form method='post' action='/delete/%s' style='display:inline;' "
            "onsubmit=\"return confirm('Delete %s?')\">"
            "<button type='submit' class='del'>delete</button></form></div>"
            % (esc(fn), human_size(sz), t, qfn, qfn, esc(fn)))
    fl = "\n".join(rows) if rows else "<p class='hint'>(no files yet)</p>"
    auth = ("<p class='hint'>Auth token <b>set</b> - add ?token=YOURKEY</p>"
            if TOKEN else "<p class='hint'>No token set (public on this LAN).</p>")
    return page_head() + auth + page_upload() + PAGE_NOTE + "<div class='sec'><h2>Files</h2>" + fl + "</div>" + PAGE_TAIL

def page_head():
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
    "<meta name='viewport' content='width=device-width,initial-scale=1'><title>File Drop</title>"
    "<style>body{font-family:system-ui,sans-serif;background:#12161f;color:#d4d4d4;margin:0;padding:1.5em}"
    ".wrap{max-width:680px;margin:0 auto}h1{color:#7ab8d8;border-bottom:1px solid #2c3444;padding-bottom:.4em}"
    ".sec{background:#1a2130;border:1px solid #2c3444;border-radius:10px;padding:1em 1.2em;margin:1em 0}"
    "h2{color:#9fbfd7;margin-top:0;font-size:1.1em}input,textarea{width:100%;padding:.5em;margin:.4em 0;"
    "background:#101623;border:1px solid #3a465c;color:#e6e6e6;border-radius:6px;box-sizing:border-box}"
    "textarea{resize:vertical;font-family:inherit}button{padding:.5em 1.2em;margin:.3em .3em .3em 0;"
    "cursor:pointer;background:#3d6ea5;color:#fff;border:none;border-radius:6px;font-size:1em}"
    "button:hover{background:#4a83bd}button.del{background:#8a3535;padding:.25em .6em;font-size:.85em}"
    "button.del:hover{background:#a04040}.file{margin:.4em 0;padding:.35em .5em;background:#101623;"
    "border-radius:6px;font-family:monospace;font-size:.95em}.meta{color:#7a869a;font-size:.85em}"
    ".hint{color:#7a869a;font-size:.85em}a{color:#7ab8d8;text-decoration:none}a:hover{text-decoration:underline}"
    "progress{width:100%;margin:.4em 0;display:none}</style></head><body><div class='wrap'>"
    "<h1>File Drop</h1>"
    "<p class='hint'>Move music, videos, and text between this stick, your computer, and your phone. "
    "Files land in <code>" + esc(DEFAULT_DIR) + "</code>.</p>")
def page_upload():
    return ("<div class='sec'><h2>Upload files</h2><p class='hint'>Max " + str(MAX_MB) + " MB per file. Multiple files supported.</p>"
    "<form method='post' enctype='multipart/form-data' action='/upload'>"
    "<input type='file' name='files' multiple required><br>"
    "<button type='submit'>Upload</button></form></div>")
PAGE_NOTE = ("<div class='sec'><h2>Quick text note</h2><form method='post' action='/note'>"
    "<input type='text' name='filename' placeholder='note.txt' required>"
    "<textarea name='content' rows='3' placeholder='Type a note...' required></textarea>"
    "<button type='submit'>Save note</button></form></div>")
PAGE_TAIL = "<p class='hint'><a href='/'>Reload</a></p></div></body></html>"

def result_html(ok, err, extra=""):
    return (page_head() +
        "<div class='sec'><h2>Result</h2>"
        "<p style='color:#7dd87d'>OK: %s</p>"
        "<p style='color:#d87d7d'>Errors: %s</p>"
        "<p><a href='/'>Back to File Drop</a></p></div>" % (esc(ok), esc(err))
        + PAGE_TAIL)

class FileDropHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass
    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path.startswith("/health"):
            cnt = len(list_files())
            self._send(200,"application/json",
                json.dumps({"ok": True, "file_count": cnt, "max_mb": MAX_MB}).encode("utf-8"))
            return
        if not is_auth(self):
            return
        # If the user just logged in via ?token=..., set a cookie and redirect
        # to the same path without the token so the URL is clean and subsequent
        # requests (download/delete/upload) stay authenticated.
        q_tok = token_from_query(self)
        if TOKEN and q_tok and hmac.compare_digest(q_tok, TOKEN):
            clean = self.path.split("?", 1)[0] or "/"
            self.send_response(302)
            self.send_header("Location", clean)
            self.send_header("Set-Cookie", "token=%s; Path=/; HttpOnly; SameSite=Lax" % urllib.parse.quote(q_tok, safe=""))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # Strip the query string (?token=...) so auth URLs still route.
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._send(200,"text/html; charset=utf-8", index_html().encode("utf-8"))
            return
        m = re.match(r"/download/(.+)$", path)
        if m:
            name = sanitize_fn(urllib.parse.unquote(m.group(1)))
            if not name:
                self._send(404,"text/plain",b"Not found")
                return
            fp = os.path.join(DEFAULT_DIR, name)
            if not os.path.isfile(fp):
                self._send(404,"text/plain",b"Not found")
                return
            with open(fp,"rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", get_mime(name))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''%s" % urllib.parse.quote(name, safe=""))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self._send(404,"text/plain",b"Not found")
    def do_POST(self):
        if not is_auth(self):
            return
        path = self.path.split("?", 1)[0]
        if path == "/upload":
            self._do_upload()
        elif path == "/note":
            self._do_note()
        elif path.startswith("/delete/"):
            self._do_del(path[8:])
        else:
            self._send(404,"text/plain",b"Not found")
    def _do_upload(self):
        ctype = self.headers.get("Content-Type","")
        if "boundary=" not in ctype:
            self._send(400,"text/plain",b"Missing boundary")
            return
        length = int(self.headers.get("Content-Length","0"))
        raw = self.rfile.read(length)
        try:
            parser = email.parser.BytesParser()
            # headersonly=False so the multipart body is actually split into
            # parts; with headersonly=True the payload stays raw and no file
            # parts are ever found.
            msg = parser.parsebytes(b"Content-Type: " + ctype.encode("utf-8") + b"\r\n\r\n" + raw)
        except Exception as e:
            self._send(400,"text/plain",("Parse error: %s" % e).encode("utf-8"))
            return
        saved, errors = [], []
        for part in msg.walk():
            disp = part.get("Content-Disposition","")
            if "form-data" not in disp:
                continue
            m = re.search(r'filename="([^"]*)"', disp)
            if not m or not m.group(1):
                continue
            name = sanitize_fn(m.group(1))
            if not name:
                errors.append("%s: bad filename" % m.group(1))
                continue
            data = part.get_payload(decode=True) or b""
            if len(data) > MAX_BYTES:
                errors.append("%s: exceeds %d MB" % (name, MAX_MB))
                continue
            fp = os.path.join(DEFAULT_DIR, name)
            tmp = fp + ".part"
            try:
                with open(tmp,"wb") as f:
                    f.write(data)
                os.replace(tmp, fp)
                saved.append(name)
            except OSError as e:
                errors.append("%s: %s" % (name,e))
                try: os.remove(tmp)
                except OSError: pass
        body = result_html(", ".join(saved) if saved else "nothing",
            ", ".join(errors) if errors else "none")
        self._send(200,"text/html; charset=utf-8", body.encode("utf-8"))
    def _do_note(self):
        length = int(self.headers.get("Content-Length","0"))
        raw = self.rfile.read(length)
        # parse_qs on bytes yields byte keys (b"filename"), which never match
        # the str keys looked up below; decode first.
        fields = urllib.parse.parse_qs(raw.decode("utf-8", "replace"))
        fname = sanitize_fn(fields.get("filename",[""])[0])
        content = fields.get("content",[""])[0]
        if not fname:
            self._send(400,"text/plain",b"Invalid filename")
            return
        if not content or not content.strip():
            self._send(400,"text/plain",b"Empty note")
            return
        if not fname.lower().endswith(".txt"):
            fname += ".txt"
        try:
            with open(os.path.join(DEFAULT_DIR, fname), "w", encoding="utf-8") as f:
                f.write(content)
        except OSError as e:
            self._send(500,"text/plain",("Write error: %s" % e).encode("utf-8"))
            return
        self._send(200,"text/html; charset=utf-8", result_html(fname,"none").encode("utf-8"))
    def _do_del(self, raw_name):
        name = sanitize_fn(urllib.parse.unquote(raw_name))
        fp = os.path.join(DEFAULT_DIR, name) if name else None
        if not fp or not os.path.isfile(fp):
            self._send(404,"text/plain",b"Not found")
            return
        try:
            os.remove(fp)
            self._send(200,"text/html; charset=utf-8", result_html("Deleted %s" % name,"none").encode("utf-8"))
        except OSError as e:
            self._send(500,"text/plain",("Delete error: %s" % e).encode("utf-8"))

class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", DEFAULT_PORT), FileDropHandler)
    print("File Drop listening on http://0.0.0.0:%d" % DEFAULT_PORT, flush=True)
    print("Transfer dir: %s" % DEFAULT_DIR, flush=True)
    print("Max file size: %d MB" % MAX_MB, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()