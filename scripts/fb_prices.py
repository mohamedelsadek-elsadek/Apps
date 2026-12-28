#!/usr/bin/env python3
"""يسحب آخر بوست من صفحة «بورصه المرشدي لتسويق الدواجن» عن طريق Apify (الخطة المجانية)
ويسجل أسعار البلدي والرزي والساسو في Firebase (poultry_prices/m) — نفس مكان «كل الأصناف» في prices.html."""
import html, json, os, re, sys, time, urllib.request, urllib.parse

TOKEN = os.environ.get("APIFY_TOKEN", "")
TEST_URL = os.environ.get("FB_TEST_URL", "").strip()  # لينك للتجربة من Run workflow (اختياري)
DRY = os.environ.get("FB_DRY", "") == "true"  # قراية بس من غير تسجيل
PAGE = TEST_URL or "https://www.facebook.com/share/1AJqogpz6h/"
DB = "https://my-app-sync-11ad9-default-rtdb.europe-west1.firebasedatabase.app/poultry_prices/m"
ACTOR = "apify~facebook-posts-scraper"
AR = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
ITEMS = [  # (اسم الصنف في البرنامج, نمط البحث في البوست)
    ("لحم بلدي (المرشدي)", r"البلد[يى]"),
    ("ديوك رزي (المرشدي)", r"ديوك\s*رز[يى]"),
    ("أحمر×رزي (المرشدي)", r"أحمر\s*[×xX*]\s*رز[يى]"),
    ("لحم ساسو (المرشدي)", r"ساسو"),
]

def parse(text):
    t = text.translate(AR)
    m = re.search(r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})", t)
    if not m:
        return None, {}
    date = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    out = {}
    for name, pat in ITEMS:
        for line in t.splitlines():
            if re.search(pat, line):
                n = re.findall(r"(\d+(?:\.\d+)?)", re.sub(pat, " ", line))
                if n:
                    out[name] = float(n[0]); break
    return date, out

def resolve(url):
    """لينك المشاركة (/share/...) مابيتقريش في Apify — نحوّله للينك الصفحة الأصلي."""
    if "/share/" not in url:
        return url
    try:
        q = urllib.request.Request(url, headers={"User-Agent": "facebookexternalhit/1.1", "Accept-Language": "ar,en;q=0.8"})
        with urllib.request.urlopen(q, timeout=30) as f:
            final, body = f.geturl(), f.read().decode("utf-8", "replace")
        m = re.search(r'property="og:url" content="([^"]+)"', body) or re.search(r'rel="canonical" href="([^"]+)"', body)
        cand = (m.group(1) if m else final).replace("&amp;", "&")
        print("اللينك بعد التحويل:", cand, "| النهائي:", final)
        for k in ("og:title", "og:description"):
            g = re.search(r'property="%s" content="([^"]*)"' % k, body)
            if g: print(k, ":", html.unescape(g.group(1))[:500])
        if "/share/" not in cand and "/login" not in cand:
            return cand if re.search(r"profile\.php|permalink\.php|story\.php|[?&]fbid=", cand) else cand.split("?")[0]
    except Exception as e:
        print("تحويل اللينك فشل:", type(e).__name__, getattr(e, "code", ""))
    return url

def apify_posts():
    actor = ACTOR
    if "/groups/" in PAGE:  # الجروبات العامة ليها أداة لوحدها
        actor = "apify~facebook-groups-scraper"
    url = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items?token={urllib.parse.quote(TOKEN)}"
    inp = {"startUrls": [{"url": resolve(PAGE)}], "resultsLimit": 10}
    if not TEST_URL:
        inp["onlyPostsNewerThan"] = "4 days"
    if "/groups/" in PAGE:
        inp = {"startUrls": [{"url": PAGE}], "resultsLimit": 20, "viewOption": "CHRONOLOGICAL"}
    body = json.dumps(inp).encode()
    r = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=280).read())

def put(name, date, v):
    key = urllib.parse.quote(name, safe="").replace(".", "%2E")
    cur = json.loads(urllib.request.urlopen(f"{DB}/{key}/{date}.json", timeout=30).read() or "null")
    if cur and cur.get("lo") == v and cur.get("hi") == v and not cur.get("del"):
        return "same"
    rec = {"u": int(time.time() * 1000), "lo": v, "hi": v}
    r = urllib.request.Request(f"{DB}/{key}/{date}.json", data=json.dumps(rec).encode(), method="PUT",
                               headers={"Content-Type": "application/json"})
    urllib.request.urlopen(r, timeout=30).read()
    return "saved"

def main():
    if len(sys.argv) > 1:  # تجربة: python fb_prices.py "نص البوست"
        print(parse(sys.argv[1])); return
    posts = apify_posts()
    print("رجع", len(posts), "بوست:", [p.get("time") or p.get("error") for p in posts])
    if DRY:
        for p in posts:
            t = (p.get("text") or "").translate(AR)
            print("-", p.get("time") or p.get("error"), "| فيه أسعار:", bool(re.search("ساسو|روز|رز[يى]|بلد[يى]", t) and re.search(r"\d{2,3}", t)), "| بعد القراية:", parse(t))
            if re.search(r"ساسو|روز|بلد|سعار", t):
                a = p.get("attachments") or []
                print("   الناشر:", (p.get("user") or {}).get("name"), "| مرفقات:", [x.get("__typename") for x in a if isinstance(x, dict)], "| النص:", repr(re.sub(r"\d{9,}", "#", t)[:700]))
        return
    for p in posts:
        date, prices = parse(p.get("text") or p.get("postText") or "")
        if date and len(prices) >= 2:
            for n, v in prices.items():
                print(date, n, v, put(n, date, v))
            return
    print("مفيش بوست أسعار في بوستات آخر 4 أيام")
    sys.exit(1)

if __name__ == "__main__":
    main()
