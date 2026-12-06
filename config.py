"""সব সেটিংস এক জায়গায়। মানগুলো পরিবেশ-চলক (Environment variable) থেকে আসে।"""
import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:  # python-dotenv না থাকলেও চলবে
    pass

def env(name, default=""):
    return os.getenv(name, default).strip()

# --- AI (OpenAI-সামঞ্জস্যপূর্ণ যেকোনো সেবা) ---
BASE = env("LLM_BASE_URL").rstrip("/")
KEY = env("LLM_API_KEY")
MODEL = env("LLM_MODEL")
VMODEL = env("LLM_VISION_MODEL")

# --- ডাটাবেস ---
DATA_DIR = env("DATA_DIR", "data")          # Render-এ Disk মাউন্ট করে এখানে /data দিন

# --- অ্যাকাউন্ট ---
INVITE = env("ACCESS_CODE")                  # সেট করলে নতুন অ্যাকাউন্ট খুলতে এই কোড লাগবে
ALLOW_SIGNUP = env("ALLOW_SIGNUP", "1") != "0"
SESSION_DAYS = int(env("SESSION_DAYS", "30"))
TRUST_PROXY = env("TRUST_PROXY", "1") != "0"  # Render/Railway-র প্রক্সির X-Forwarded-For বিশ্বাস করা

# --- রেট লিমিট (সংখ্যা / সময়) ---
RATE_IP_PER_MIN = int(env("RATE_IP_PER_MIN", "240"))
RATE_CHAT_PER_MIN = int(env("RATE_CHAT_PER_MIN", "20"))
RATE_AUTH_PER_10MIN = int(env("RATE_AUTH_PER_10MIN", "10"))
RATE_UPLOAD_PER_HOUR = int(env("RATE_UPLOAD_PER_HOUR", "30"))

# --- জ্ঞানভান্ডার (RAG) ---
EMBED_MODEL = env("EMBED_MODEL")             # খালি থাকলে BM25 (কীওয়ার্ড) খোঁজা চলে
EMBED_BASE = env("EMBED_BASE_URL").rstrip("/") or BASE
EMBED_KEY = env("EMBED_API_KEY") or KEY
KB_MIN_COS = float(env("KB_MIN_COS", "0.5"))
MAX_UPLOAD_BYTES = int(env("MAX_UPLOAD_MB", "8")) * 1024 * 1024
MAX_DOCS = int(env("MAX_DOCS", "50"))

# --- স্মৃতি ---
AUTO_MEMORY = env("AUTO_MEMORY", "1") != "0"
MAX_MEMORIES = int(env("MAX_MEMORIES", "200"))

# --- রিয়েলটাইম ভয়েস (OpenAI Realtime, WebRTC) ---
RT_KEY = env("REALTIME_API_KEY")
RT_BASE = env("REALTIME_BASE_URL", "https://api.openai.com/v1").rstrip("/")
RT_MODEL = env("REALTIME_MODEL", "gpt-realtime")
RT_VOICE_F = env("REALTIME_VOICE_FEMALE", "marin")
RT_VOICE_M = env("REALTIME_VOICE_MALE", "cedar")

VERSION = "2.0"
