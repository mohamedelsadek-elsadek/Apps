#!/usr/bin/env python3
"""تقرير الرواد الليلي: بيقرا البيانات من القاعدة المقفولة، ويشغّل distributor.html نفسه عشان الأرقام تطابق البرنامج،
ويبعت ملفين PDF على جروب تليجرام المربوط من الإعدادات.
بيقرا بس. الحاجة الوحيدة اللي بيكتبها: tg/rep = آخر يوم اتبعت.
الريبو عام: ممنوع طباعة أي بيانات أو مفاتيح هنا."""
import datetime as dt, functools, http.server, json, os, sys, threading, time, urllib.request, uuid
from zoneinfo import ZoneInfo
API = "AIzaSyCkHFswzw1lMfuYlvAgFr5YBXMNmsoEJYA"  # مفتاح ويب عام، موجود في البرنامج نفسه
ROOT = "https://layer-clients-default-rtdb.europe-west1.firebasedatabase.app/dist/rowad1"
TZ = ZoneInfo("Africa/Cairo"); WAIT = 3 * 3600 + 600

def cairo(): return dt.datetime.now(TZ)

def plan(now, force=False):
    """(اليوم المطلوب، ثواني الانتظار) أو None لو لسه بدري."""
    if force: return now.date(), 0
    if now.hour < 12: return now.date() - dt.timedelta(days=1), 0
    mid = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(0, 1), TZ)
    left = (mid.astimezone(dt.timezone.utc) - now.astimezone(dt.timezone.utc)).total_seconds()
    return (now.date(), left) if left <= WAIT else None

def call(url, body=None, method=None, ctype="application/json"):
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    q = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": ctype} if data else {})
    with urllib.request.urlopen(q, timeout=90) as r: return json.loads(r.read() or b"null")

def login():
    u = os.environ["ROWAD_USER"].strip().lower(); u = u if "@" in u else u + "@layer-clients.app"
    return call(f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={API}", {"email": u, "password": os.environ["ROWAD_PASS"].strip(), "returnSecureToken": True})["idToken"]

def serve(folder):
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=folder))
    threading.Thread(target=s.serve_forever, daemon=True).start(); return s.server_port

def render(recs, day, out):
    """بيرجع (نص الملخص، [مسارات PDF]). مفيش أي اتصال بالقاعدة من جوه الصفحة."""
    from playwright.sync_api import sync_playwright
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); port = serve(root)
    d = day.isoformat(); nice = day.strftime("%d/%m/%Y"); files = []
    with sync_playwright() as p:
        b = p.chromium.launch(**({"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}))
        c = b.new_context(timezone_id="Africa/Cairo", locale="ar-EG", viewport={"width": 1100, "height": 900}, service_workers="block")
        ok = ("http://127.0.0.1:%d/" % port, "https://fonts.googleapis.com/", "https://fonts.gstatic.com/")
        c.route("**/*", lambda r: r.continue_() if r.request.url.startswith(ok) else r.abort())
        g = c.new_page(); g.clock.set_fixed_time(dt.datetime.combine(day, dt.time(23, 59), TZ))
        g.goto(ok[0] + "distributor.html"); g.wait_for_selector("#main [data-a=demoGo]")
        g.evaluate("""rs=>{MODE='live';idb=null;me={name:'التقرير',role:'admin'};DB=new Map(rs.filter(goodRec).map(r=>[r.id,r]));recalc()}""", recs)
        for name, title, sub, fn in (("بيان-يومي", "البيان اليومي", nice, "dayDoc"), ("حال-الشركة", "تقرير حال الشركة", "حتى " + nice, "stateDoc")):
            g.evaluate("""([t,s,f,d])=>{closeView();printTbl(t,s,f==='dayDoc'?dayDoc(d):stateDoc(d));document.body.classList.add('pr')}""", [title, sub, fn, d])
            g.evaluate("document.fonts.ready.then(()=>1)")
            path = os.path.join(out, f"{name}-{d}.pdf")
            g.pdf(path=path, format="A4", print_background=True, margin={k: "11mm" for k in ("top", "bottom", "left", "right")}, display_header_footer=True, header_template="<span></span>",
                  footer_template="<div style='font-size:8px;width:100%;text-align:center'><span class='pageNumber'></span> / <span class='totalPages'></span></div>")
            files.append(path)
        cap = g.evaluate("d=>dayCap(d)", d); b.close()
    return cap, files

def send(tg, cap, files):
    def post(chat):
        bd = uuid.uuid4().hex; o = b""
        media = [{"type": "document", "media": f"attach://f{i}", **({"caption": cap} if i == len(files) - 1 else {})} for i in range(len(files))]
        for k, v in (("chat_id", chat), ("media", json.dumps(media))): o += f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for i, f in enumerate(files): o += f'--{bd}\r\nContent-Disposition: form-data; name="f{i}"; filename="{os.path.basename(f)}"\r\nContent-Type: application/pdf\r\n\r\n'.encode() + open(f, "rb").read() + b"\r\n"
        return call(f"https://api.telegram.org/bot{tg['t']}/sendMediaGroup", o + f"--{bd}--\r\n".encode(), "POST", f"multipart/form-data; boundary={bd}")
    try: post(tg["c"])
    except urllib.error.HTTPError as e:
        new = (json.loads(e.read() or b"{}").get("parameters") or {}).get("migrate_to_chat_id")
        if not new: raise
        post(str(new)); return str(new)

def main():
    force = os.environ.get("FORCE") == "true"; pl = plan(cairo(), force)
    if "--gate" in sys.argv:
        go = bool(pl) and bool(os.environ.get("ROWAD_USER")) and bool(os.environ.get("ROWAD_PASS"))
        if go and not force: go = (call(f"{ROOT}/tg.json?auth={login()}") or {}).get("rep", "") < pl[0].isoformat()
        print("go" if go else "skip"); open(os.environ["GITHUB_OUTPUT"], "a").write(f"go={str(go).lower()}\n"); return
    if not pl: return
    day, wait = pl
    if wait > 0: print("waiting for midnight"); time.sleep(wait)
    tk = login(); tg = call(f"{ROOT}/tg.json?auth={tk}") or {}
    if not tg.get("t"): print("telegram not linked yet"); return
    print("::add-mask::" + tg["t"])
    if not force and tg.get("rep", "") >= day.isoformat(): print("already sent"); return
    recs = [json.loads(x["j"]) for x in (call(f"{ROOT}/r.json?auth={tk}") or {}).values()]
    out = os.environ.get("RUNNER_TEMP", "/tmp"); cap, files = render(recs, day, out)
    new = send(tg, cap, files); st = {} if force else {"rep": day.isoformat()}
    if new: st["c"] = new
    if st: call(f"{ROOT}/tg.json?auth={tk}", st, "PATCH")
    print("sent")

if __name__ == "__main__":
    try: main()
    except Exception as e:  # من غير تفاصيل: السجل عام
        print("failed:", type(e).__name__, getattr(e, "code", "")); sys.exit(1)
