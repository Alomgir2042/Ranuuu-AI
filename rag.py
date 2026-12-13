"""জ্ঞানভান্ডার: নথি থেকে টেক্সট বের করা, ছোট টুকরো (chunk) করা, খোঁজা।
খোঁজার পদ্ধতি: EMBED_MODEL থাকলে ভেক্টর (cosine), না থাকলে BM25 কীওয়ার্ড; দুটো থাকলে মিলিয়ে।
ভেক্টর SQLite-এ রাখা হয় (আলাদা Vector DB নয়), ব্যক্তিগত আকারের জন্য যথেষ্ট।"""
import io, math, re, unicodedata, array
import config, db, llm

class DocError(Exception):
    pass

# ---------- টেক্সট বের করা ----------
TEXT_EXT = {"txt", "md", "markdown", "csv", "json", "log", "tsv"}

def extract_text(name, data):
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in TEXT_EXT:
        return data.decode("utf-8-sig", "replace")
    if ext == "pdf":
        try: from pypdf import PdfReader
        except ImportError: raise DocError("সার্ভারে pypdf নেই (requirements.txt থেকে ইনস্টল করুন)")
        try:
            rd = PdfReader(io.BytesIO(data))
            if rd.is_encrypted:
                try: rd.decrypt("")
                except Exception: raise DocError("PDF-টি পাসওয়ার্ড দিয়ে আটকানো")
            out = []
            for pg in rd.pages[:300]:
                try: out.append(pg.extract_text() or "")
                except Exception: out.append("")
        except DocError: raise
        except Exception: raise DocError("PDF পড়া যায়নি")
        txt = "\n\n".join(out)
        if not txt.strip(): raise DocError("PDF-এ টেক্সট পাওয়া যায়নি (স্ক্যান করা ছবি হলে OCR লাগবে, সেটা এখনো নেই)")
        return txt
    if ext == "docx":
        try: import docx
        except ImportError: raise DocError("সার্ভারে python-docx নেই (requirements.txt থেকে ইনস্টল করুন)")
        try:
            d = docx.Document(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.append(" | ".join(c.text.strip() for c in row.cells))
        except Exception: raise DocError("DOCX পড়া যায়নি")
        return "\n\n".join(parts)
    raise DocError("এই ধরনের ফাইল চলে না (চলবে: PDF, DOCX, TXT, MD, CSV, JSON)")

# ---------- টুকরো করা ----------
def chunk_text(text, size=900, overlap=120):
    text = re.sub(r"[ \t\u00a0]+", " ", text.replace("\r", "")).strip()
    paras = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    pieces = []
    for p in paras:
        if len(p) <= size: pieces.append(p); continue
        sents = [s for s in re.findall(r"[^।.!?\n]+[।.!?]?\s*", p) if s.strip()]
        cur = ""
        for s in sents:
            while len(s) > size:                      # অতি লম্বা বাক্য কেটে নিন
                if cur: pieces.append(cur.strip()); cur = ""
                pieces.append(s[:size]); s = s[size:]
            if len(cur) + len(s) > size and cur: pieces.append(cur.strip()); cur = ""
            cur += s
        if cur.strip(): pieces.append(cur.strip())
    chunks, cur = [], ""
    for p in pieces:
        if cur and len(cur) + len(p) + 2 > size:
            chunks.append(cur); cur = (cur[-overlap:] + "\n" if overlap else "") + p
        else:
            cur = (cur + "\n\n" + p) if cur else p
    if cur.strip(): chunks.append(cur)
    return [c.strip() for c in chunks if c.strip()]

# ---------- টোকেন (বাংলা সহ) ----------
_BN = re.compile("[\u0980-\u09ff]")
_SUF = sorted(["গুলোকে", "গুলোর", "গুলো", "গুলি", "দের", "েরা", "ের", "কে", "তে", "টির", "টা", "টি", "রা", "য়", "র", "ে", "ও"], key=len, reverse=True)
STOP = set("এবং ও কি কী কে এই এটা এটি ওটা যে সে আমি আমার আমাকে তুমি তোমার হয় হবে করে করা জন্য থেকে মধ্যে না নাকি তা তার the a an is are of to and in on for what how".split())

def _stem(t):
    if _BN.search(t):
        for s in _SUF:
            if t.endswith(s):
                # Ensure the root word is at least 2 characters after stripping
                if len(t) - len(s) >= 2:
                    return t[: -len(s)]
        return t
    # Basic English stemming
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"): return t[:-1]
    return t

def tokens(text):
    # Tokenize by splitting on non-letter/number/mark characters for robustness
    # The existing character-based logic is good, just making sure we handle
    # punctuation and spacing properly before stemming
    text = re.sub(r'[^\u0980-\u09ff\w]', ' ', text)
    out = text.lower().split()
    return [_stem(t) for t in out if t]

# ---------- সংরক্ষণ ----------
def _pack(v): return array.array("f", v).tobytes()
def _unpack(b):
    a = array.array("f"); a.frombytes(b); return a

def ingest(uid, name, text, kind="doc"):
    chunks = chunk_text(text)[:1500] if kind == "doc" else [text.strip()]
    if not chunks: raise DocError("নথিতে কোনো টেক্সট নেই")
    embs = [None] * len(chunks)
    embedded = False
    if kind == "doc" and config.EMBED_MODEL:
        try:
            vecs = []
            for i in range(0, len(chunks), 32):
                vecs += llm.embed(chunks[i:i + 32])
            embs = [_pack(v) for v in vecs]
            embedded = True
        except Exception:
            embs = [None] * len(chunks)
    rows = [(c, " ".join(tokens(c)), e) for c, e in zip(chunks, embs)]
    did = db.add_doc(uid, name[:120], kind, len(text), rows)
    return {"id": did, "name": name[:120], "chunks": len(rows), "chars": len(text), "embedded": embedded}

# ---------- খোঁজা ----------
def _bm25(q_terms, index):
    N = len(index)
    docs = [r["toks"].split() for r in index]
    avg = sum(len(d) for d in docs) / max(1, N) or 1
    df = {}
    for d in docs:
        for t in set(d): df[t] = df.get(t, 0) + 1
    res = {}
    qs = set(q_terms)
    for r, d in zip(index, docs):
        if not d: continue
        tf = {}
        for t in d:
            if t in qs: tf[t] = tf.get(t, 0) + 1
        if not tf: continue
        s = 0.0
        for t, f in tf.items():
            idf = math.log(1 + (N - df[t] + .5) / (df[t] + .5))
            s += idf * f * 2.5 / (f + 1.5 * (.25 + .75 * len(d) / avg))
        res[r["id"]] = (s, len(tf) / len(qs))
    return res

def _cos(a, b):
    dot = na = nb = 0.0
    for x, y in zip(a, b):
        dot += x * y; na += x * x; nb += y * y
    return dot / math.sqrt(na * nb) if na and nb else 0.0

# RRF (Reciprocal Rank Fusion) parameters - can be tuned via config
RRF_K = 60  # Standard RRF parameter, lower = more weight to top results
BM25_TF_RATIO_MIN = 0.25  # Lower threshold for BM25 term frequency ratio
COSINE_MIN = 0.45  # Lower threshold for cosine similarity

def search(uid, query, k=4):
    index = db.chunk_index(uid)
    if not index: return []
    q_terms = [t for t in tokens(query) if t not in STOP]
    ranked = {}
    bm = _bm25(q_terms, index) if q_terms else {}
    # Filter BM25 results with minimum term frequency ratio
    bm_ok = {i: v for i, v in bm.items() if v[1] >= BM25_TF_RATIO_MIN}
    # Apply Reciprocal Rank Fusion for BM25
    for rank, (i, _) in enumerate(sorted(bm_ok.items(), key=lambda kv: -kv[1][0])[:30]):
        ranked[i] = ranked.get(i, 0) + 1.0 / (RRF_K + rank + 1)
    # Apply Reciprocal Rank Fusion for vector cosine similarity
    if config.EMBED_MODEL and any(r["emb"] for r in index):
        try:
            qv = llm.embed([query[:1000]])[0]
            sims = sorted(((_cos(qv, _unpack(r["emb"])), r["id"]) for r in index if r["emb"]), reverse=True)[:30]
            for rank, (s, i) in enumerate(sims):
                if s >= COSINE_MIN:
                    ranked[i] = ranked.get(i, 0) + 1.0 / (RRF_K + rank + 1)
        except Exception:
            pass
    # Boost documents that appear in both BM25 and cosine results (hybrid bonus)
    top = sorted(ranked, key=lambda i: -ranked[i])[:k]
    texts = db.chunks_by_ids(uid, top)
    meta = {r["id"]: r for r in index}
    return [{"id": i, "doc_id": meta[i]["doc_id"], "doc": meta[i]["name"], "text": texts.get(i, "")} for i in top if i in texts]
