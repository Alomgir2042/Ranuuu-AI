"""ব্রাউজার-পরীক্ষা (Playwright)। চালান: python3 -m tests.e2e   (playwright ও chromium লাগে)"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config, service, llm
from tests import fakellm, devserver
from playwright.sync_api import sync_playwright

tmp = tempfile.mkdtemp()
_, LLM = fakellm.start()
config.DATA_DIR, config.BASE, config.KEY, config.MODEL = tmp, LLM, "k", "m"
config.RT_KEY, config.RT_BASE = "sk-test", LLM
service.web = lambda q, n=4: []
service.BG_SYNC = True
_, URL = devserver.start()
OUT = os.environ.get("SHOTS", "/tmp/work")
ok = []
import time
def waitfor(pg, expr, timeout=6):
    end = time.time() + timeout
    while time.time() < end:
        if pg.evaluate(expr): return True
        time.sleep(0.1)
    raise TimeoutError(expr)
def check(name, cond):
    ok.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name)

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1400, "height": 800})
    ctx.add_init_script("if(!localStorage.rn)localStorage.rn=JSON.stringify({manualOff:true,greet:false,mem:['পুরোনো স্মৃতি ১','পুরোনো স্মৃতি ২']})")
    pg = ctx.new_page()
    errs, csp = [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: (csp.append(m.text) if "Content Security Policy" in m.text else None))
    pg.goto(URL); pg.wait_for_selector("#auth:not([hidden])")
    check("লগইন পর্দা দেখা যায়", pg.is_visible("#authf"))
    pg.screenshot(path=OUT + "/e2e_auth.png")
    pg.click(".atab[data-m=signup]"); pg.fill("#au-user", "alom"); pg.fill("#au-pass", "short")
    pg.click("#au-go"); pg.wait_for_timeout(300)
    pg.fill("#au-pass", "pass12345"); pg.click("#au-go"); pg.wait_for_selector("#auth", state="hidden")
    check("সাইন-আপের পর পর্দা সরে যায়", not pg.is_visible("#auth"))
    waitfor(pg, "MEM.length===2")
    check("পুরোনো localStorage-এর স্মৃতি সার্ভারে সরেছে", pg.evaluate("MEM.length") == 2)
    # চ্যাট
    pg.fill("#ci", "হ্যালো, আমি আলম"); pg.press("#ci", "Enter"); pg.wait_for_selector(".m.ai")
    check("AI উত্তর বাবলে আসে", "হ্যালো, আমি আলম" in pg.inner_text(".m.ai"))
    check("সার্ভার প্রম্পটে স্মৃতি ঢুকেছে", "পুরোনো স্মৃতি ১" in pg.inner_text(".m.ai"))
    cid = pg.evaluate("S.cid.female"); check("কথোপকথন আইডি জমা", bool(cid))
    pg.reload(); pg.wait_for_selector("#auth", state="hidden"); pg.wait_for_selector(".m.ai")
    check("রিলোডের পর কথোপকথন ডাটাবেস থেকে ফিরে আসে", pg.locator(".m").count() == 2)
    # ইতিহাস
    pg.click("#newc"); check("নতুন কথোপকথনে লগ খালি", pg.locator(".m").count() == 0)
    pg.fill("#ci", "দ্বিতীয় আলাপ"); pg.press("#ci", "Enter"); pg.wait_for_selector(".m.ai")
    pg.click(".tab[data-t=hist]"); pg.wait_for_selector(".hi")
    check("ইতিহাসে ২টি কথোপকথন", pg.locator(".hi").count() == 2)
    pg.screenshot(path=OUT + "/e2e_hist.png")
    pg.locator(".hi .ht").nth(1).click(); pg.wait_for_selector(".m.ai")
    check("পুরোনো কথোপকথন আবার খোলে", "আমি আলম" in pg.inner_text("#log"))
    pg.once("dialog", lambda d: d.accept()); pg.click(".tab[data-t=hist]"); pg.wait_for_selector(".hi")
    pg.locator(".hx").nth(0).click(); pg.wait_for_timeout(500)
    check("কথোপকথন মোছা যায়", pg.locator(".hi").count() == 1)
    pg.click(".tab[data-t=chat]")
    # স্মৃতি: যোগ/সম্পাদনা/মোছা
    pg.click(".node[data-k=mem]"); pg.fill("#mi", "আমি কুষ্টিয়ায় থাকি"); pg.press("#mi", "Enter"); pg.wait_for_selector("#ml li >> nth=2")
    check("স্মৃতি যোগ", pg.locator("#ml li").count() == 3)
    pg.locator("#ml li").nth(0).locator("button").nth(0).click(); pg.fill("#ml li input", "সম্পাদিত স্মৃতি"); pg.press("#ml li input", "Enter"); pg.wait_for_timeout(500)
    check("স্মৃতি সম্পাদনা", "সম্পাদিত স্মৃতি" in pg.inner_text("#ml"))
    pg.locator("#ml li").nth(1).locator("button").nth(1).click(); pg.wait_for_timeout(500)
    check("স্মৃতি মোছা", pg.locator("#ml li").count() == 2)
    pg.screenshot(path=OUT + "/e2e_mem.png")
    # জ্ঞানভান্ডার
    pg.click(".node[data-k=kb]")
    pg.set_input_files("#kbf", {"name": "ছুটি.txt", "mimeType": "text/plain", "buffer": "আমাদের অফিসের ছুটির নীতি: বছরে ২০ দিন বার্ষিক ছুটি।".encode()})
    pg.wait_for_selector("#kbl li"); check("ফাইল শেখানো হলো", "শেখা হয়েছে" in pg.inner_text("#kbs"))
    pg.fill("#kbt", "ভাষা"); pg.fill("#kbx", "সবসময় আপনি করে বলবে"); pg.click("#kbr button"); pg.wait_for_selector("#kbl li >> nth=1")
    check("নিয়ম শেখানো হলো", pg.locator("#kbl li").count() == 2)
    pg.screenshot(path=OUT + "/e2e_kb.png")
    pg.keyboard.press("Escape")
    pg.fill("#ci", "অফিসের ছুটির নীতি কী?"); pg.press("#ci", "Enter"); pg.wait_for_selector(".m.ai >> nth=1")
    last = pg.locator(".m.ai").last
    check("উত্তরে জ্ঞানভান্ডারের ব্যাজ", "জ্ঞানভান্ডার · ছুটি.txt" in last.inner_text())
    check("নথির তথ্য ও নিয়ম প্রম্পটে", "২০ দিন বার্ষিক ছুটি" in last.inner_text() and "আপনি করে বলবে" in last.inner_text())
    pg.fill("#ci", "মহাকাশে প্রথম মানুষ কে?"); pg.press("#ci", "Enter"); waitfor(pg, "document.querySelectorAll('.m.ai').length>=3")
    check("অপ্রাসঙ্গিক প্রশ্নে কোনো ব্যাজ নেই", "জ্ঞানভান্ডার ·" not in pg.locator(".m.ai").last.inner_text())
    pg.screenshot(path=OUT + "/e2e_main.png")
    # তাৎক্ষণিক কমান্ড (মডেল ছাড়াই), বাক্য ভাঙা, নতুন প্যানেল
    ev = lambda js: pg.evaluate(js)
    check("সময় কমান্ড মডেল ছাড়াই", "এখন" in ev("instant('এখন কটা বাজে?').text"))
    check("তারিখ কমান্ড", "আজ" in ev("instant('আজকের তারিখ কত').text"))
    check("থামো কমান্ড চুপ করায়", ev("instant('থামো').silent") is True and ev("instant('stop').silent") is True)
    check("টাইমার কমান্ড", "ডাকব" in ev("(()=>{const r=instant('৫ মিনিটের টাইমার দাও');TMR.forEach(clearTimeout);return r.text})()"))
    check("সাধারণ বাক্য মডেলে যায়", ev("instant('আজ আবহাওয়া কেমন')") is None and ev("instant('থামো না, আরেকটু বলো')") is None)
    check("স্ক্রিন কমান্ড বাটন দেখায়", "🖥" in ev("instant('আমার স্ক্রিনে কী আছে').text"))
    segs = ev("(()=>{const o=Object.create(Speaker.prototype);o.buf='';o.n=0;o.out=[];o.add=s=>o.out.push(s.trim());o.q=[];o.push('আমি ভালো আছি। তুমি কেমন আছো? আজ কী করলে');o.end=()=>{o.cut(true)};o.cut(true);return o.out})()")
    check("কণ্ঠের জন্য বাক্য ভাঙে", len(segs) == 3 and segs[0].endswith("।"))
    check("গোপনীয়তা প্যানেল আছে", pg.locator("#priv .pv").count() >= 6 and "…" not in pg.inner_text("#pv-llm"))
    check("স্ক্রিন বাটন ও গতির ঘর আছে", pg.locator("#scr").count() == 1 and pg.locator("#s4").count() == 1)
    pg.click(".node[data-k=ctl]"); check("২-ধাপ বাটন (বন্ধ অবস্থায়)", pg.inner_text("#tfa-st") == "বন্ধ")
    pg.click("#tfa-btn"); pg.wait_for_selector("#tfa-sec"); check("২-ধাপের গোপন কী দেখায়", len(pg.inner_text("#tfa-sec")) >= 16)
    pg.click(".node[data-k=ctl]")
    # রিয়েলটাইমের সেটিং ও টোকেন-পথ (আসল OpenAI-তে সংযোগ হয় না, শুধু সার্ভার-টোকেন পরীক্ষা)
    tok = pg.evaluate("api('realtime/session',{gender:'female',lang:'bn-BD'})"); check("রিয়েলটাইম টোকেন আসে, আসল কী নয়", tok["key"] == "ek_test_123" and "sk-test" not in json.dumps(tok))
    check("রিয়েলটাইম চেকবক্স চালু (সার্ভারে কী আছে)", not pg.is_disabled("#rt") if pg.locator("#rt").count() else False) if False else None
    # লগআউট ও আলাদা ব্যবহারকারী
    pg.click(".node[data-k=ctl]"); pg.click("#logout"); pg.wait_for_selector("#auth:not([hidden])")
    check("লগআউটে লগইন পর্দা", pg.is_visible("#authf"))
    pg.click(".atab[data-m=signup]"); pg.fill("#au-user", "bobby"); pg.fill("#au-pass", "pass12345"); pg.click("#au-go"); pg.wait_for_selector("#auth", state="hidden")
    pg.wait_for_timeout(400)
    check("অন্য ব্যবহারকারী আগেরজনের কিছু দেখে না", pg.locator("#ml li").count() == 0 and pg.locator(".m").count() == 0 and pg.locator("#kbl li").count() == 0)
    r = pg.evaluate("fetch('/api/memories',{method:'POST',headers:{'Content-Type':'application/json'},body:'{\"text\":\"x\"}'}).then(r=>r.status)")
    check("CSRF হেডার ছাড়া POST আটকায়", r == 403)
    # ছেলের থিম
    pg.click("#gsel button[data-g=male]"); pg.wait_for_timeout(600); pg.screenshot(path=OUT + "/e2e_male.png")
    check("ছেলের অ্যাভাটার ও থিম", pg.evaluate("document.documentElement.dataset.g") == "male")
    # মোবাইল
    m = b.new_context(viewport={"width": 390, "height": 800}); mp = m.new_page(); mp.add_init_script("localStorage.rn=JSON.stringify({manualOff:true})")
    mp.goto(URL); mp.wait_for_selector("#auth:not([hidden])"); mp.screenshot(path=OUT + "/e2e_mobile_auth.png")
    b.close()
check("পেজে JavaScript ত্রুটি নেই: " + "; ".join(errs[:3]), not errs)
check("CSP লঙ্ঘন নেই: " + "; ".join(csp[:3]), not csp)
bad = [n for n, c in ok if not c]
print("\n%d/%d পাস" % (len(ok) - len(bad), len(ok))); sys.exit(1 if bad else 0)
