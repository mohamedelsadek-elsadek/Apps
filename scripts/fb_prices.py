#!/usr/bin/env python3
"""يسحب آخر بوستات جروب «اولاد ابو عوض للدواجن» عن طريق Apify (الخطة المجانية)، أو بوست المرشدي لو اتحط لينكه في Run workflow،
ويسجل أسعار الروزي والساسو (والبلدي من المرشدي) في Firebase (poultry_prices/m) — نفس مكان «كل الأصناف» في prices.html."""
import datetime, html, json, os, re, sys, time, zoneinfo, urllib.request, urllib.parse

TOKEN = os.environ.get("APIFY_TOKEN", "")
TEST_URL = os.environ.get("FB_TEST_URL", "").strip()  # لينك للتجربة من Run workflow (اختياري)
DRY = os.environ.get("FB_DRY", "") == "true"  # قراية بس من غير تسجيل
PAGE = TEST_URL or "https://www.facebook.com/groups/733560591649066/"  # جروب «اولاد ابو عوض للدواجن» (عام)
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

ROZ = r"رو?ز[يى]"
GROUP_ITEMS = [
    ("ديوك روزي (أبو عوض)", r"ديوك\s*" + ROZ),
    ("أحمر×روزي (أبو عوض)", r"[أا]حمر\s*(?:[×xX*]|في|ف)?\s*" + ROZ),
    ("لحم ساسو (أبو عوض)", r"ساسو"),
]
CAIRO = zoneinfo.ZoneInfo("Africa/Cairo")

def parse_group(post):
    """بوستات الجروب: الصنف والسعر في نفس السطر ولازم بعد الرقم «ج». من غير تاريخ في النص = يوم نشر البوست."""
    t = (post.get("text") or "").translate(AR)
    ts = post.get("time")
    if not ts:
        return None, {}
    day = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(CAIRO).date()
    m = re.search(r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})", t)
    if m:
        try:
            d = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            if abs((d - day).days) > 1:
                return None, {}  # تاريخ غريب: ماتسجلش
            day = d
        except ValueError:
            pass
    out = {}
    for line in t.splitlines():
        if re.search(r"عتاق|كتكوت|كتاكيت|أمهات|امهات", line):
            continue
        n = re.findall(r"(\d{2,3}(?:\.\d+)?)\s*ج", line)
        if len(n) != 1 or not 40 <= float(n[0]) <= 300:
            continue
        for name, pat in GROUP_ITEMS:
            if re.search(pat, line):
                out[name] = float(n[0])
    return day.isoformat(), out

def group_days(posts):
    """أقل وأعلى سعر اتكتب في اليوم لكل صنف."""
    days = {}
    for p in posts:
        d, o = parse_group(p)
        for n, v in o.items():
            lo, hi = days.get((d, n), (v, v))
            days[(d, n)] = (min(lo, v), max(hi, v))
    return days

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
        inp = {"startUrls": [{"url": PAGE}], "resultsLimit": 20 if TEST_URL else 6, "viewOption": "CHRONOLOGICAL"}
    body = json.dumps(inp).encode()
    r = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=280).read())

def get(url):
    return json.loads(urllib.request.urlopen(url, timeout=30).read() or "null") or {}

def put(name, date, lo, hi=None):
    hi = lo if hi is None else hi
    url = f"{DB}/{urllib.parse.quote(name, safe='')}/{date}.json"
    # البرنامج نفسه بيحفظ التعديل اليدوي تحت المفتاح المشفّر (psKey) — لو أحدث من بتاعنا نسيبه
    enc = urllib.parse.quote(name, safe="!'()*~-_.").replace(".", "%2E")
    cur, man = get(url), get(f"{DB}/{urllib.parse.quote(enc, safe='')}/{date}.json")
    if man and man.get("u", 0) > cur.get("u", 0):
        return "معدّل بإيدك - اتساب"
    if cur and cur.get("lo") == lo and cur.get("hi") == hi and not cur.get("del"):
        return "same"
    rec = {"u": int(time.time() * 1000), "lo": lo, "hi": hi}
    r = urllib.request.Request(url, data=json.dumps(rec).encode(), method="PUT",
                               headers={"Content-Type": "application/json"})
    urllib.request.urlopen(r, timeout=30).read()
    return "saved"

def main():
    if len(sys.argv) > 1:  # تجربة: python fb_prices.py "نص البوست"
        print(parse(sys.argv[1])); return
    posts = apify_posts()
    print("رجع", len(posts), "بوست:", [p.get("time") or p.get("error") for p in posts])
    if "/groups/" in PAGE:
        if not any(p.get("time") for p in posts):
            print("الجروب مارجعش بوستات"); sys.exit(1)
        days = group_days(posts)
        for (d, n), (lo, hi) in sorted(days.items()):
            print(d, n, lo, hi, "تجربة" if DRY else put(n, d, lo, hi))
        if not days:
            print("مفيش أسعار مكتوبة في آخر البوستات (ممكن تكون صورة)")
        return
    if DRY:
        for p in posts:
            print("-", p.get("time") or p.get("error"), parse(p.get("text") or ""))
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
