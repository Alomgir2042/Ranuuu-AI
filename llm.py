"""AI সেবার সাথে যোগাযোগ (শুধু Python-এর নিজস্ব urllib, বাড়তি প্যাকেজ লাগে না)।
এই ফাংশনগুলো ব্লকিং; async কোড থেকে asyncio.to_thread দিয়ে ডাকা হয়।"""
import json, logging, time, urllib.request, urllib.error
import config

log = logging.getLogger("ranuuu")

class LLMError(Exception):
    def __init__(self, status, detail=""):
        self.status, self.detail = status, detail
        super().__init__(self.user_message())

    def user_message(self):
        s = self.status
        d = (self.detail or "").lower()
        if s == 429 and "insufficient_quota" in d:
            return "AI সেবার ক্রেডিট/কোটা শেষ বা নেই (insufficient_quota)। OpenAI-তে Billing থেকে ক্রেডিট যোগ করুন, অথবা সেবার ড্যাশবোর্ডে কোটা দেখুন।"
        if s == 429: return "AI সেবার সীমা (429) শেষ। কিছুক্ষণ পরে আবার চেষ্টা করুন, অথবা Render-এ অন্য মডেল/কী দিন।"
        if s in (401, 403): return "AI সেবা API কী গ্রহণ করছে না (%d)। LLM_API_KEY ঠিক আছে কিনা দেখুন।" % s
        if s == 404: return "AI সেবা মডেল বা ঠিকানা পায়নি (404)। LLM_MODEL ও LLM_BASE_URL দেখুন।"
        if s == 502 and d == "empty": return "AI সেবা খালি উত্তর দিয়েছে। আবার চেষ্টা করুন।"
        if s == 0: return "AI সেবার সাথে যোগাযোগ করা যায়নি। কিছুক্ষণ পরে চেষ্টা করুন।"
        return "AI সেবা ত্রুটি %d" % s

def post_json(url, headers, payload, timeout=60, retries=2):
    data = json.dumps(payload).encode()
    h = {"Content-Type": "application/json", "User-Agent": "ranuuu-ai/" + config.VERSION, **headers}
    last = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=h, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = ""
            try: body = e.read().decode("utf-8", "replace")[:500]
            except Exception: pass
            last = LLMError(e.code, body)
            log.warning("AI সেবার উত্তর %s: %s", e.code, body[:300])
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                try: wait = min(float(e.headers.get("Retry-After", "")), 4.0)
                except Exception: wait = 0.8 * (2 ** attempt)
                time.sleep(wait)
                continue
            raise last
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = LLMError(0, str(e))
            if attempt < retries:
                time.sleep(0.8 * (2 ** attempt)); continue
            raise last
        except ValueError:
            raise LLMError(502, "invalid json")
    raise last or LLMError(0)

def get_json(url, headers, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "ranuuu-ai/" + config.VERSION, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = ""
        try: body = e.read().decode("utf-8", "replace")[:500]
        except Exception: pass
        raise LLMError(e.code, body)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LLMError(0)
    except ValueError:
        raise LLMError(502, "invalid json")

# ---- শুধু API কী দিলেই চলার ব্যবস্থা: কী দেখে সেবা চেনা, আর চালু মডেল নিজে খুঁজে নেওয়া ----
PREFIX = [("sk-or-", "https://openrouter.ai/api/v1"), ("gsk_", "https://api.groq.com/openai/v1"),
          ("AIza", "https://generativelanguage.googleapis.com/v1beta/openai"), ("sk-", "https://api.openai.com/v1")]
PREFER = {"groq": ["openai/gpt-oss-120b", "qwen/qwen3.6-27b", "openai/gpt-oss-20b"],
          "openai": ["gpt-6-luna", "gpt-6.1-terra", "gpt-5.4-nano", "gpt-5.4-mini"],
          "gemini": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash"]}
BAD = ("embed", "whisper", "tts", "audio", "realtime", "transcribe", "image", "moderation", "guard", "safeguard",
       "rerank", "compound", "orpheus", "playai", "dall", "search", "instruct-0")
HINT = ("flash-lite", "nano", "luna", "mini", "instant", "small", "flash", "8b", "20b")
_auto = {"model": None, "key": None}

def base_url():
    if config.BASE: return config.BASE
    for pre, url in PREFIX:
        if (config.KEY or "").startswith(pre): return url
    return ""

def provider(base):
    b = base.lower()
    for n, h in (("groq", "groq.com"), ("openai", "api.openai.com"), ("gemini", "googleapis.com"), ("openrouter", "openrouter.ai")):
        if h in b: return n
    return "other"

def pick_model(base, ids):
    ids = [i[7:] if i.startswith("models/") else i for i in ids if isinstance(i, str)]
    good = [i for i in ids if not any(x in i.lower() for x in BAD)]
    p = provider(base)
    for want in PREFER.get(p, []):
        if want in good: return want
    if p == "openrouter":
        free = [i for i in good if i.endswith(":free")]
        if free: return free[0]
    for h in HINT:
        for i in good:
            if h in i.lower(): return i
    return good[0] if good else None

def _discover():
    base = base_url()
    j = get_json(base + "/models", {"Authorization": "Bearer " + config.KEY})
    m = pick_model(base, [x.get("id", "") for x in j.get("data", []) if isinstance(x, dict)])
    if not m: raise LLMError(404, "no usable model")
    _auto.update(model=m, key=(base, config.KEY))
    log.warning("স্বয়ংক্রিয়ভাবে মডেল বেছে নেওয়া হলো: %s", m)
    return m

def model_for(model=None):
    if model: return model
    if _auto["model"] and _auto["key"] == (base_url(), config.KEY): return _auto["model"]
    if config.MODEL: return config.MODEL
    return _discover()

def missing():
    out = []
    if not config.KEY: out.append("LLM_API_KEY")
    if not base_url(): out.append("LLM_BASE_URL")
    return out

def configured():
    return not missing()

def _chat(msgs, model):
    j = post_json(base_url() + "/chat/completions", {"Authorization": "Bearer " + config.KEY},
                  {"model": model, "messages": msgs})
    try:
        text = j["choices"][0]["message"]["content"] or ""
    except Exception:
        raise LLMError(502, "unexpected response")
    if not text.strip(): raise LLMError(502, "empty")
    return text

def chat(msgs, model=None):
    first = model_for(model)
    try:
        return _chat(msgs, first)
    except LLMError as e:
        bad_model = e.status == 404 or (e.status == 400 and "model" in (e.detail or "").lower())
        if model or not bad_model: raise
        log.warning("মডেল '%s' চলছে না (%s), নতুন মডেল খোঁজা হচ্ছে", first, e.status)
        _auto["model"] = None
        alt = _discover()
        if alt == first: raise
        return _chat(msgs, alt)

def _open_stream(msgs, model, timeout):
    data = json.dumps({"model": model, "messages": msgs, "stream": True}).encode()
    h = {"Content-Type": "application/json", "Authorization": "Bearer " + config.KEY, "User-Agent": "ranuuu-ai/" + config.VERSION}
    try:
        return urllib.request.urlopen(urllib.request.Request(base_url() + "/chat/completions", data=data, headers=h, method="POST"), timeout=timeout)
    except urllib.error.HTTPError as e:
        body = ""
        try: body = e.read().decode("utf-8", "replace")[:500]
        except Exception: pass
        log.warning("AI সেবার (stream) উত্তর %s: %s", e.code, body[:300])
        raise LLMError(e.code, body)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMError(0, str(e))

def stream_chat(msgs, model=None, timeout=60):
    """উত্তরের টুকরো (delta) একে একে দেয়। ব্লকিং জেনারেটর; থ্রেড থেকে চালাতে হয়।"""
    first = model_for(model)
    try:
        r = _open_stream(msgs, first, timeout)
    except LLMError as e:
        bad_model = e.status == 404 or (e.status == 400 and "model" in (e.detail or "").lower())
        if model or not bad_model: raise
        _auto["model"] = None
        alt = _discover()
        if alt == first: raise
        r = _open_stream(msgs, alt, timeout)
    got = False
    with r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"): continue
            p = line[5:].strip()
            if p == "[DONE]": break
            try: d = json.loads(p)["choices"][0]["delta"].get("content")
            except Exception: continue
            if d:
                got = True
                yield d
    if not got: raise LLMError(502, "empty")

def embed(texts):
    """টেক্সটের তালিকা -> ভেক্টরের তালিকা। EMBED_MODEL সেট না থাকলে ডাকা হয় না।"""
    j = post_json((config.EMBED_BASE or base_url()) + "/embeddings", {"Authorization": "Bearer " + config.EMBED_KEY},
                  {"model": config.EMBED_MODEL, "input": texts})
    try:
        data = sorted(j["data"], key=lambda d: d.get("index", 0))
        return [d["embedding"] for d in data]
    except Exception:
        raise LLMError(502, "unexpected embedding response")
