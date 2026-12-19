"""পরীক্ষার ডেভ-সার্ভার: FastAPI ছাড়া একই routes.dispatch চালায় (ব্রাউজার-পরীক্ষার জন্য)।"""
import asyncio, json, mimetypes, os, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qsl
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import routes

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _go(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0)); raw = self.rfile.read(n) if n else b""
        headers = {k.lower(): v for k, v in self.headers.items()}
        cookies = {}
        for part in headers.get("cookie", "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1); cookies[k] = v
        if u.path == "/api/chat/stream" and self.command == "POST":
            st, payload, agen = asyncio.run(routes.dispatch_stream(u.path, headers, cookies, raw, self.client_address[0]))
            if agen is None:
                b = json.dumps(payload, ensure_ascii=False).encode()
                self.send_response(st); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
                self.end_headers(); self.wfile.write(b); return
            async def collect():
                return [(json.dumps(i, ensure_ascii=False) + "\n").encode() async for i in agen]
            b = b"".join(asyncio.run(collect()))
            self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b); return
        if u.path.startswith("/api/"):
            st, payload, ck = asyncio.run(routes.dispatch(self.command, u.path, dict(parse_qsl(u.query)), headers, cookies, raw, self.client_address[0]))
            b = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(st); self.send_header("Content-Type", "application/json")
            if ck:
                nm, val, age = ck
                self.send_header("Set-Cookie", "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d" % (nm, val or "", age))
        else:
            p = u.path.lstrip("/") or "index.html"
            fp = os.path.join(STATIC, p)
            if not os.path.isfile(fp): self.send_response(404); self.end_headers(); return
            b = open(fp, "rb").read()
            self.send_response(200); self.send_header("Content-Type", mimetypes.guess_type(fp)[0] or "application/octet-stream")
        for k, v in routes.SECURITY_HEADERS.items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _go

def start(port=0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]
