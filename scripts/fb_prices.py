#!/usr/bin/env python3
"""يسحب آخر بوست من صفحة «بورصه المرشدي لتسويق الدواجن» عن طريق Apify (الخطة المجانية)
ويسجل أسعار البلدي والرزي والساسو في Firebase (poultry_prices/m) — نفس مكان «كل الأصناف» في prices.html."""
import json, os, re, sys, time, urllib.request, urllib.parse

TOKEN = os.environ.get("APIFY_TOKEN", "")
PAGE = os.environ.get("FB_PAGE_URL", "https://www.facebook.com/share/1AJqogpz6h/")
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

def apify_posts():
    url = f"https://api.apify.com/v2/acts/{ACTOR}/run-sync-get-dataset-items?token={urllib.parse.quote(TOKEN)}"
    body = json.dumps({"startUrls": [{"url": PAGE}], "resultsLimit": 3}).encode()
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
    for p in posts:
        date, prices = parse(p.get("text") or p.get("postText") or "")
        if date and len(prices) >= 2:
            for n, v in prices.items():
                print(date, n, v, put(n, date, v))
            return
    print("مفيش بوست أسعار في آخر 3 بوستات"); sys.exit(1)

if __name__ == "__main__":
    main()
