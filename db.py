"""SQLite ডাটাবেস। প্রতিটি কুয়েরিতে user_id থাকে, তাই এক ব্যবহারকারী অন্যের ডেটা দেখতে পায় না।"""
import os, sqlite3, time, json, uuid, threading
from contextlib import contextmanager
import config

_init_lock = threading.Lock()
_ready = set()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  pw_hash TEXT NOT NULL,
  auto_memory INTEGER NOT NULL DEFAULT 1,
  created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created REAL NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS memories(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  text TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'user',
  created REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_mem_user ON memories(user_id);
CREATE TABLE IF NOT EXISTS convs(
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  character TEXT NOT NULL DEFAULT 'female', title TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_conv_user ON convs(user_id, updated);
CREATE TABLE IF NOT EXISTS msgs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conv_id TEXT NOT NULL REFERENCES convs(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT 'text', sources TEXT NOT NULL DEFAULT '{}', ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_msg_conv ON msgs(conv_id, id);
CREATE TABLE IF NOT EXISTS kb_docs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'doc', chars INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_doc_user ON kb_docs(user_id);
CREATE TABLE IF NOT EXISTS kb_chunks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  doc_id INTEGER NOT NULL REFERENCES kb_docs(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  idx INTEGER NOT NULL, text TEXT NOT NULL, toks TEXT NOT NULL DEFAULT '', emb BLOB);
CREATE INDEX IF NOT EXISTS ix_chunk_user ON kb_chunks(user_id);
CREATE TABLE IF NOT EXISTS hits(key TEXT NOT NULL, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_hits ON hits(key, ts);
"""

def path():
    return os.path.join(config.DATA_DIR, "ranuuu.db")

@contextmanager
def conn():
    p = path()
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    if p not in _ready:
        with _init_lock:
            if p not in _ready:
                c = sqlite3.connect(p, timeout=15)
                try:
                    c.execute("PRAGMA journal_mode=WAL")
                    c.executescript(SCHEMA)
                    for stmt in ("ALTER TABLE users ADD COLUMN totp_secret TEXT NOT NULL DEFAULT ''",
                                 "ALTER TABLE users ADD COLUMN totp_last INTEGER NOT NULL DEFAULT 0",
                                 "ALTER TABLE convs ADD COLUMN summary TEXT NOT NULL DEFAULT ''",
                                 "ALTER TABLE convs ADD COLUMN sum_upto INTEGER NOT NULL DEFAULT 0"):
                        try: c.execute(stmt)
                        except sqlite3.OperationalError: pass          # কলাম আগেই আছে
                    c.commit()
                finally:
                    c.close()
                _ready.add(p)
    c = sqlite3.connect(p, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

now = time.time

# ---------------- ব্যবহারকারী ও সেশন ----------------
def create_user(username, pw_hash):
    with conn() as c:
        try:
            cur = c.execute("INSERT INTO users(username,pw_hash,created) VALUES(?,?,?)", (username, pw_hash, now()))
        except sqlite3.IntegrityError:
            raise ValueError("exists")
        return cur.lastrowid

def user_by_name(username):
    with conn() as c:
        r = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        return dict(r) if r else None

def user_by_id(uid):
    with conn() as c:
        r = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None

def count_users():
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]

def set_auto_memory(uid, on):
    with conn() as c:
        c.execute("UPDATE users SET auto_memory=? WHERE id=?", (1 if on else 0, uid))

def set_totp(uid, secret):
    with conn() as c:
        c.execute("UPDATE users SET totp_secret=?, totp_last=0 WHERE id=?", (secret, uid))

def set_totp_last(uid, step):
    with conn() as c:
        c.execute("UPDATE users SET totp_last=? WHERE id=?", (step, uid))

def create_session(uid, token_hash, days):
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE expires<?", (now(),))
        c.execute("INSERT INTO sessions(token_hash,user_id,created,expires) VALUES(?,?,?,?)",
                  (token_hash, uid, now(), now() + days * 86400))

def session_user(token_hash):
    with conn() as c:
        r = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>?",
                      (token_hash, now())).fetchone()
        return dict(r) if r else None

def delete_session(token_hash):
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))

def delete_user(uid):
    with conn() as c:
        c.execute("DELETE FROM users WHERE id=?", (uid,))

# ---------------- স্মৃতি ----------------
def list_memories(uid):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,text,source,created,updated FROM memories WHERE user_id=? ORDER BY id", (uid,))]

def add_memory(uid, text, source="user"):
    """নতুন হলে id দেয়; আগেই থাকলে None; সীমা পার হলে ValueError।"""
    text = text.strip()
    with conn() as c:
        if c.execute("SELECT 1 FROM memories WHERE user_id=? AND lower(text)=lower(?)", (uid, text)).fetchone():
            return None
        if c.execute("SELECT COUNT(*) FROM memories WHERE user_id=?", (uid,)).fetchone()[0] >= config.MAX_MEMORIES:
            raise ValueError("limit")
        return c.execute("INSERT INTO memories(user_id,text,source,created,updated) VALUES(?,?,?,?,?)",
                         (uid, text, source, now(), now())).lastrowid

def update_memory(uid, mid, text):
    with conn() as c:
        return c.execute("UPDATE memories SET text=?,updated=?,source='user' WHERE id=? AND user_id=?",
                         (text.strip(), now(), mid, uid)).rowcount > 0

def delete_memory(uid, mid):
    with conn() as c:
        return c.execute("DELETE FROM memories WHERE id=? AND user_id=?", (mid, uid)).rowcount > 0

# ---------------- কথোপকথন ----------------
def new_conv(uid, character="female", title=""):
    cid = uuid.uuid4().hex
    with conn() as c:
        c.execute("INSERT INTO convs(id,user_id,character,title,created,updated) VALUES(?,?,?,?,?,?)",
                  (cid, uid, character, title, now(), now()))
    return cid

def get_conv(uid, cid):
    with conn() as c:
        r = c.execute("SELECT * FROM convs WHERE id=? AND user_id=?", (cid, uid)).fetchone()
        return dict(r) if r else None

def list_convs(uid, character=None, limit=100):
    q = ("SELECT c.id,c.title,c.character,c.created,c.updated,"
         "(SELECT COUNT(*) FROM msgs m WHERE m.conv_id=c.id) AS n FROM convs c WHERE c.user_id=?")
    a = [uid]
    if character:
        q += " AND c.character=?"; a.append(character)
    q += " ORDER BY c.updated DESC LIMIT ?"; a.append(limit)
    with conn() as c:
        return [dict(r) for r in c.execute(q, a)]

def set_title(uid, cid, title):
    with conn() as c:
        return c.execute("UPDATE convs SET title=? WHERE id=? AND user_id=?", (title, cid, uid)).rowcount > 0

def delete_conv(uid, cid):
    with conn() as c:
        return c.execute("DELETE FROM convs WHERE id=? AND user_id=?", (cid, uid)).rowcount > 0

def add_msg(uid, cid, role, content, mode="text", sources=None):
    with conn() as c:
        if not c.execute("SELECT 1 FROM convs WHERE id=? AND user_id=?", (cid, uid)).fetchone():
            raise KeyError("conv")
        mid = c.execute("INSERT INTO msgs(conv_id,user_id,role,content,mode,sources,ts) VALUES(?,?,?,?,?,?,?)",
                        (cid, uid, role, content, mode, json.dumps(sources or {}, ensure_ascii=False), now())).lastrowid
        c.execute("UPDATE convs SET updated=? WHERE id=?", (now(), cid))
        return mid

def delete_msg(uid, mid):
    with conn() as c:
        c.execute("DELETE FROM msgs WHERE id=? AND user_id=?", (mid, uid))

def conv_messages(uid, cid, limit=300):
    with conn() as c:
        rows = c.execute("SELECT id,role,content,mode,sources,ts FROM msgs WHERE conv_id=? AND user_id=? "
                         "ORDER BY id DESC LIMIT ?", (cid, uid, limit)).fetchall()
    out = []
    for r in reversed(rows):
        d = dict(r)
        try: d["sources"] = json.loads(d["sources"] or "{}")
        except Exception: d["sources"] = {}
        out.append(d)
    return out

def last_msgs(uid, cid, n):
    return [{"role": m["role"], "content": m["content"]} for m in conv_messages(uid, cid, n)]

def count_user_msgs(uid, cid):
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM msgs WHERE conv_id=? AND user_id=? AND role='user'", (cid, uid)).fetchone()[0]

def last_user_ts(uid, before_id=None):
    """ব্যবহারকারীর আগের বার্তার সময় (সব কথোপকথন মিলিয়ে); before_id দিলে সেটার আগেরটা।"""
    with conn() as c:
        if before_id:
            r = c.execute("SELECT ts FROM msgs WHERE user_id=? AND role='user' AND id<? ORDER BY id DESC LIMIT 1", (uid, before_id)).fetchone()
        else:
            r = c.execute("SELECT ts FROM msgs WHERE user_id=? AND role='user' ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
        return r["ts"] if r else None

def count_msgs(uid, cid):
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM msgs WHERE conv_id=? AND user_id=?", (cid, uid)).fetchone()[0]

def msgs_range(uid, cid, offset, limit):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT role,content FROM msgs WHERE conv_id=? AND user_id=? ORDER BY id LIMIT ? OFFSET ?",
                                            (cid, uid, limit, offset))]

def set_summary(uid, cid, summary, upto):
    with conn() as c:
        c.execute("UPDATE convs SET summary=?, sum_upto=? WHERE id=? AND user_id=?", (summary, upto, cid, uid))

def recent_summaries(uid, exclude_cid, n=2):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT title,summary,updated FROM convs WHERE user_id=? AND id<>? AND summary<>'' ORDER BY updated DESC LIMIT ?",
            (uid, exclude_cid or "", n))]

# ---------------- জ্ঞানভান্ডার ----------------
def count_docs(uid):
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM kb_docs WHERE user_id=?", (uid,)).fetchone()[0]

def add_doc(uid, name, kind, chars, chunks):
    """chunks = [(text, toks, emb_bytes|None), ...]"""
    with conn() as c:
        did = c.execute("INSERT INTO kb_docs(user_id,name,kind,chars,created) VALUES(?,?,?,?,?)",
                        (uid, name, kind, chars, now())).lastrowid
        c.executemany("INSERT INTO kb_chunks(doc_id,user_id,idx,text,toks,emb) VALUES(?,?,?,?,?,?)",
                      [(did, uid, i, t, k, e) for i, (t, k, e) in enumerate(chunks)])
        return did

def list_docs(uid):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT d.id,d.name,d.kind,d.chars,d.created,"
            "(SELECT COUNT(*) FROM kb_chunks k WHERE k.doc_id=d.id) AS chunks,"
            "(SELECT COUNT(*) FROM kb_chunks k WHERE k.doc_id=d.id AND k.emb IS NOT NULL) AS embedded "
            "FROM kb_docs d WHERE d.user_id=? ORDER BY d.id DESC", (uid,))]

def delete_doc(uid, did):
    with conn() as c:
        return c.execute("DELETE FROM kb_docs WHERE id=? AND user_id=?", (did, uid)).rowcount > 0

def rules(uid):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT d.name, k.text FROM kb_docs d JOIN kb_chunks k ON k.doc_id=d.id "
            "WHERE d.user_id=? AND d.kind='rule' ORDER BY d.id", (uid,))]

def chunk_index(uid):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT k.id,k.doc_id,d.name,k.toks,k.emb FROM kb_chunks k JOIN kb_docs d ON d.id=k.doc_id "
            "WHERE k.user_id=? AND d.kind='doc'", (uid,))]

def chunks_by_ids(uid, ids):
    if not ids: return {}
    with conn() as c:
        q = "SELECT id,text FROM kb_chunks WHERE user_id=? AND id IN (%s)" % ",".join("?" * len(ids))
        return {r["id"]: r["text"] for r in c.execute(q, [uid, *ids])}

# ---------------- রেট লিমিট (ডাটাবেসে, তাই রিস্টার্টেও টিকে থাকে) ----------------
def hit(key, window):
    t = now()
    with conn() as c:
        c.execute("DELETE FROM hits WHERE key=? AND ts<?", (key, t - window))
        c.execute("INSERT INTO hits(key,ts) VALUES(?,?)", (key, t))
        n = c.execute("SELECT COUNT(*) FROM hits WHERE key=?", (key,)).fetchone()[0]
        if n % 50 == 0:
            c.execute("DELETE FROM hits WHERE ts<?", (t - 7200,))
        return n

# ---------------- এক্সপোর্ট ----------------
def export_user(uid):
    with conn() as c:
        u = c.execute("SELECT username,created FROM users WHERE id=?", (uid,)).fetchone()
    convs = []
    for cv in list_convs(uid, None, 1000):
        convs.append({**cv, "messages": [{"role": m["role"], "content": m["content"], "mode": m["mode"], "ts": m["ts"]}
                                          for m in conv_messages(uid, cv["id"], 5000)]})
    return {"user": dict(u) if u else {}, "memories": [m["text"] for m in list_memories(uid)],
            "conversations": convs, "knowledge": [{"name": d["name"], "kind": d["kind"], "chars": d["chars"]} for d in list_docs(uid)]}
