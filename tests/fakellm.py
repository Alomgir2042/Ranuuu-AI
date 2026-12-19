"""পরীক্ষার জন্য নকল AI সার্ভার (OpenAI-সামঞ্জস্যপূর্ণ + Realtime client_secrets)।"""
import json, threading, hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE = {"fail": 0, "fail_status": 429, "mem_json": "[]", "log": [], "emb_dim": 16}

def vec(text, dim=16):
    v = [0.0] * dim
    for w in text.lower().split():
        h = int(hashlib.md5(w.encode()).hexdigest(), 16)
        v[h % dim] += 1.0
    return v

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj, extra=None):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); body = json.loads(self.rfile.read(n) or b"{}")
        STATE["log"].append((self.path, self.headers.get("Authorization"), self.headers.get("OpenAI-Safety-Identifier"), body))
        if self.path.endswith("/chat/completions"):
            if STATE["fail"] > 0:
                STATE["fail"] -= 1
                return self._send(STATE["fail_status"], {"error": "limit"}, {"Retry-After": "0"})
            msgs = body["messages"]
            sysm = msgs[0]["content"] if msgs and msgs[0]["role"] == "system" else ""
            last = msgs[-1]["content"]
            if isinstance(last, list): last = last[0]["text"]
            if "JSON অ্যারে" in last:
                return self._send(200, {"choices": [{"message": {"content": STATE["mem_json"]}}]})
            content = "SYS::%s::USER::%s" % (sysm, last)
            if body.get("stream"):
                self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
                for i in range(0, len(content), 40):
                    self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": content[i:i + 40]}}]}) + "\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n"); return
            return self._send(200, {"choices": [{"message": {"content": content}}]})
        if self.path.endswith("/embeddings"):
            inp = body["input"]; inp = [inp] if isinstance(inp, str) else inp
            return self._send(200, {"data": [{"index": i, "embedding": vec(t, STATE["emb_dim"])} for i, t in enumerate(inp)]})
        if self.path.endswith("/realtime/client_secrets"):
            return self._send(200, {"value": "ek_test_123", "expires_at": 1999999999, "session": body.get("session")})
        self._send(404, {"error": "nope"})

def start():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]
