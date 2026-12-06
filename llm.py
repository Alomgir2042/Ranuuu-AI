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

def configured():
    return all((config.BASE, config.KEY, config.MODEL))

def missing():
    return [n for n, v in (("LLM_BASE_URL", config.BASE), ("LLM_API_KEY", config.KEY), ("LLM_MODEL", config.MODEL)) if not v]

def chat(msgs, model=None):
    j = post_json(config.BASE + "/chat/completions", {"Authorization": "Bearer " + config.KEY},
                  {"model": model or config.MODEL, "messages": msgs})
    try:
        return j["choices"][0]["message"]["content"] or ""
    except Exception:
        raise LLMError(502, "unexpected response")

def embed(texts):
    """টেক্সটের তালিকা -> ভেক্টরের তালিকা। EMBED_MODEL সেট না থাকলে ডাকা হয় না।"""
    j = post_json(config.EMBED_BASE + "/embeddings", {"Authorization": "Bearer " + config.EMBED_KEY},
                  {"model": config.EMBED_MODEL, "input": texts})
    try:
        data = sorted(j["data"], key=lambda d: d.get("index", 0))
        return [d["embedding"] for d in data]
    except Exception:
        raise LLMError(502, "unexpected embedding response")
