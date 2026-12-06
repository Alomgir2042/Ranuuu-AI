"""পাসওয়ার্ড হ্যাশ, সেশন টোকেন, ইনপুট যাচাই।"""
import hashlib, hmac, os, re, secrets, base64

_N, _R, _P = 2 ** 14, 8, 1

def hash_password(pw):
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt$%d$%d$%d$%s$%s" % (_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(h).decode())

def verify_password(pw, stored):
    try:
        _, n, r, p, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False

def new_token():
    t = secrets.token_urlsafe(32)
    return t, token_hash(t)

def token_hash(t):
    return hashlib.sha256(t.encode()).hexdigest()

_UN = re.compile(r"^[A-Za-z0-9_.@-]{3,32}$")

def valid_username(u):
    return bool(_UN.match(u or ""))

def password_problem(p):
    if not isinstance(p, str) or len(p) < 8: return "পাসওয়ার্ড কমপক্ষে ৮ অক্ষরের হতে হবে"
    if len(p) > 200: return "পাসওয়ার্ড অনেক বড়"
    if p.lower() in {"password", "12345678", "123456789", "qwertyui", "11111111", "password1"}: return "এই পাসওয়ার্ড অনেক সহজ, অন্যটি দিন"
    return None

def check_invite(given, expected):
    return hmac.compare_digest((given or "").encode(), expected.encode())
