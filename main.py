import os, httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv()
BASE = os.getenv("LLM_BASE_URL", "").rstrip("/")
KEY, MODEL, CODE = os.getenv("LLM_API_KEY", ""), os.getenv("LLM_MODEL", ""), os.getenv("ACCESS_CODE", "")
app = FastAPI()
PERSONAS = {"বন্ধু": "তুমি Ranuuu, ব্যবহারকারীর কাছের বন্ধু। আন্তরিক ও সহজ ভাষায় কথা বলো।",
            "শিক্ষক": "তুমি Ranuuu, ধৈর্যশীল শিক্ষক। ধাপে ধাপে উদাহরণ দিয়ে বোঝাও।",
            "সহকারী": "তুমি Ranuuu, দক্ষ ব্যক্তিগত সহকারী। সংক্ষিপ্ত ও কাজের উত্তর দাও।"}

class Chat(BaseModel):
    messages: list[dict]
    memory: list[str] = []
    persona: str = "বন্ধু"
    search: bool = True

class Brief(BaseModel):
    memory: list[str] = []

def auth(x):
    if CODE and x != CODE: raise HTTPException(401, "অ্যাক্সেস কোড ভুল (সেটিংসে দিন)")
    if not (BASE and KEY and MODEL): raise HTTPException(500, ".env ফাইলে LLM সেটিং নেই")

def web(q, n=4):
    try:
        try: from ddgs import DDGS
        except ImportError: from duckduckgo_search import DDGS
        return [{"title": r["title"], "url": r["href"], "snippet": r["body"]} for r in DDGS().text(q, max_results=n)]
    except Exception:
        return []

async def llm(msgs):
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{BASE}/chat/completions", headers={"Authorization": f"Bearer {KEY}"},
                         json={"model": MODEL, "messages": msgs})
    if r.status_code != 200: raise HTTPException(502, f"AI সেবা ত্রুটি {r.status_code}")
    return r.json()["choices"][0]["message"]["content"]

@app.post("/api/chat")
async def chat(b: Chat, x_access: str = Header("")):
    auth(x_access)
    sys = PERSONAS.get(b.persona, PERSONAS["বন্ধু"]) + " ব্যবহারকারী যে ভাষায় লেখে সেই ভাষায় (বাংলা/ইংরেজি) উত্তর দাও।"
    if b.memory: sys += "\nব্যবহারকারী সম্পর্কে যা জানো:\n- " + "\n- ".join(b.memory[:30])
    src = []
    if b.search and b.messages:
        src = web(str(b.messages[-1].get("content", ""))[:200])
        if src: sys += "\nওয়েব ফলাফল (দরকার হলে ব্যবহার করো, না হলে উপেক্ষা করো):\n" + "\n".join(f"- {s['title']}: {s['snippet']}" for s in src)
    msgs = [{"role": "system", "content": sys}] + [{"role": m["role"], "content": m["content"]} for m in b.messages[-12:]]
    return {"reply": await llm(msgs), "sources": src[:3]}

@app.post("/api/brief")
async def brief(b: Brief, x_access: str = Header("")):
    auth(x_access)
    topics = (b.memory[:3] or ["বাংলাদেশ আজকের খবর", "প্রযুক্তি খবর", "AI খবর"])
    picks = []
    for t in topics:
        r = web(t + " আজকের খবর", 1)
        if r: picks.append(r[0])
    if not picks: return {"picks": [], "summary": "আজ কিছু পাওয়া যায়নি।"}
    txt = "\n".join(f"{p['title']}: {p['snippet']}" for p in picks)
    s = await llm([{"role": "user", "content": "এই খবরগুলোর ২ বাক্যের বাংলা সারাংশ দাও, আর একটা করণীয় বলো:\n" + txt}])
    return {"picks": picks, "summary": s}

app.mount("/", StaticFiles(directory="static", html=True), name="static")
