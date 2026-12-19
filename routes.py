"""URL -> ফাংশনের টেবিল ও অনুরোধ-ডিসপ্যাচ। FastAPI ও পরীক্ষার ডেভ-সার্ভার দুটোই এটা ব্যবহার করে।"""
import asyncio, json, logging, re
import config, db, security, service
from service import ApiError

log = logging.getLogger("ranuuu")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    "Content-Security-Policy": ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
                                "img-src 'self' data: blob:; media-src 'self' blob:; "
                                "connect-src 'self' https://api.openai.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"),
}

class Ctx:
    def __init__(self, method, path, query, headers, cookies, ip, body):
        self.method, self.path, self.query, self.headers, self.cookies, self.ip, self.body = method, path, query, headers, cookies, ip, body
        self.user = None; self.token = cookies.get("rn_session"); self.params = {}; self.cookie = None

ROUTES = []
def route(method, pattern, fn, auth=True):
    p = re.sub(r"\{(\w+):int\}", r"(?P<\1>\\d+)", pattern)
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", p) + "$")
    ROUTES.append((method, rx, fn, auth))

S = service
route("GET", "/config", S.config_info, auth=False)
route("POST", "/auth/signup", S.signup, auth=False)
route("POST", "/auth/login", S.login, auth=False)
route("POST", "/auth/logout", S.logout, auth=False)
route("GET", "/me", S.me)
route("PATCH", "/me", S.patch_me)
route("POST", "/account/delete", S.delete_account)
route("GET", "/export", S.export_data)
route("GET", "/memories", S.mem_list)
route("POST", "/memories", S.mem_add)
route("POST", "/memories/import", S.mem_import)
route("PUT", "/memories/{id:int}", S.mem_update)
route("DELETE", "/memories/{id:int}", S.mem_delete)
route("GET", "/conversations", S.conv_list)
route("POST", "/conversations", S.conv_create)
route("GET", "/conversations/{id}", S.conv_get)
route("PATCH", "/conversations/{id}", S.conv_rename)
route("DELETE", "/conversations/{id}", S.conv_delete)
route("POST", "/conversations/{id}/messages", S.conv_append)
route("POST", "/chat", S.chat)
route("POST", "/brief", S.brief)
route("GET", "/kb", S.kb_list)
route("POST", "/kb/upload", S.kb_upload)
route("POST", "/kb/rule", S.kb_rule)
route("POST", "/kb/search", S.kb_search)
route("DELETE", "/kb/{id:int}", S.kb_delete)
route("POST", "/realtime/session", S.rt_session)
route("POST", "/tts", S.tts)
route("POST", "/greet", S.greet)
route("POST", "/2fa/setup", S.totp_setup)
route("POST", "/2fa/enable", S.totp_enable)
route("POST", "/2fa/disable", S.totp_disable)

def client_ip(headers, peer):
    if config.TRUST_PROXY:
        xf = headers.get("x-forwarded-for", "")
        if xf: return xf.split(",")[0].strip()[:64]
    return peer or "?"

async def dispatch(method, path, query, headers, cookies, raw, peer):
    """(status, payload dict, cookie|None) ফেরত দেয়। headers-এর কী ছোট হাতের।"""
    ip = client_ip(headers, peer)
    try:
        if not path.startswith("/api/"): return 404, {"detail": "পাওয়া যায়নি"}, None
        p = path[4:]
        if db.hit("ip:" + ip, 60) > config.RATE_IP_PER_MIN:
            return 429, {"detail": "অনেক দ্রুত অনুরোধ, এক মিনিট অপেক্ষা করুন"}, None
        found = None
        path_exists = False
        for m, rx, fn, auth in ROUTES:
            mt = rx.match(p)
            if mt:
                path_exists = True
                if m == method: found = (fn, auth, mt.groupdict()); break
        if not found:
            return (405 if path_exists else 404), {"detail": "পাওয়া যায়নি"}, None
        fn, auth, params = found
        if method != "GET" and headers.get("x-rn") != "1":
            return 403, {"detail": "অনুরোধ অবৈধ (CSRF)"}, None
        body = {}
        if raw:
            try: body = json.loads(raw.decode("utf-8"))
            except Exception: return 400, {"detail": "অনুরোধের ডেটা ঠিক নয়"}, None
            if not isinstance(body, dict): return 400, {"detail": "অনুরোধের ডেটা ঠিক নয়"}, None
        ctx = Ctx(method, p, query, headers, cookies, ip, body)
        ctx.params = params
        if ctx.token:
            ctx.user = db.session_user(security.token_hash(ctx.token))
        if auth and not ctx.user:
            return 401, {"detail": "আগে লগইন করুন"}, None
        res = fn(ctx)
        if asyncio.iscoroutine(res): res = await res
        return 200, res, ctx.cookie
    except ApiError as e:
        return e.status, {"detail": e.detail}, None
    except Exception:
        log.exception("unhandled error on %s %s", method, path)
        return 500, {"detail": "সার্ভারে ত্রুটি হয়েছে, আবার চেষ্টা করুন"}, None


async def dispatch_stream(path, headers, cookies, raw, peer):
    """শুধু /api/chat/stream। (status, payload, async-generator|None)।  একই রেট-লিমিট, CSRF ও লগইন-যাচাই।"""
    ip = client_ip(headers, peer)
    try:
        if db.hit("ip:" + ip, 60) > config.RATE_IP_PER_MIN:
            return 429, {"detail": "অনেক দ্রুত অনুরোধ, এক মিনিট অপেক্ষা করুন"}, None
        if headers.get("x-rn") != "1": return 403, {"detail": "অনুরোধ অবৈধ (CSRF)"}, None
        try: body = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception: return 400, {"detail": "অনুরোধের ডেটা ঠিক নয়"}, None
        if not isinstance(body, dict): return 400, {"detail": "অনুরোধের ডেটা ঠিক নয়"}, None
        ctx = Ctx("POST", "/chat/stream", {}, headers, cookies, ip, body)
        if ctx.token: ctx.user = db.session_user(security.token_hash(ctx.token))
        if not ctx.user: return 401, {"detail": "আগে লগইন করুন"}, None
        st = await S._prepare(ctx)
        return 200, None, S.chat_stream_body(st)
    except ApiError as e:
        return e.status, {"detail": e.detail}, None
    except Exception:
        log.exception("unhandled error on stream")
        return 500, {"detail": "সার্ভারে ত্রুটি হয়েছে, আবার চেষ্টা করুন"}, None
