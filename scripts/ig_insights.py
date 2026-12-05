"""
Yummy Healthyi BH — سحب أرقام الإنستقرام اليومية من Instagram Graph API الرسمي.

الإعداد (مرة وحدة):
  ملف .env في جذر المشروع فيه:
    META_PAGE_TOKEN=...      (توكن الصفحة — ما ينتهي إذا انأخذ من توكن مستخدم طويل المدى)
    IG_USER_ID=...           (رقم حساب الإنستقرام البزنس)

التشغيل:
  python scripts/ig_insights.py            -> يطبع ملخص + يحفظ data/insights/YYYY-MM-DD.json
  python scripts/ig_insights.py --setup    -> يكتشف IG_USER_ID وتوكن الصفحة من META_USER_TOKEN

قراءة فقط — السكربت ما ينشر ولا يرسل ولا يعدل أي شي.
"""
import json
import os
import sys
import datetime as dt
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.path.join(ROOT, ".env")
OUT_DIR = os.path.join(ROOT, "data", "insights")
API = "https://graph.facebook.com/v23.0"


def load_env():
    env = {}
    if os.path.exists(ENV):
        for line in open(ENV, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def save_env(env):
    with open(ENV, "w", encoding="utf-8") as f:
        f.write("# أسرار — لا تشاركه ولا ترفعه لأي مكان\n")
        for k, v in env.items():
            f.write(f"{k}={v}\n")


RATE_LIMIT_CODES = {4, 17, 32, 613}   # ميتا: حد الطلبات (تطبيق / مستخدم / حساب)
MAX_RETRIES = 3


def get(path, token, **params):
    params["access_token"] = token
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = json.load(e).get("error", {})
            limited = e.code == 429 or body.get("code") in RATE_LIMIT_CODES
            if limited and attempt < MAX_RETRIES:
                # انتظار متصاعد: دقيقة، ثم دقيقتين، ثم ثلاث
                time.sleep(60 * (attempt + 1))
                continue
            raise SystemExit(f"API error on {path}: {body.get('message')}")


def setup():
    env = load_env()
    user_token = env.get("META_USER_TOKEN")
    if not user_token:
        raise SystemExit("حط META_USER_TOKEN في .env أول")
    pages = get("me/accounts", user_token, fields="id,name,access_token,instagram_business_account{id,username}")
    for p in pages.get("data", []):
        ig = p.get("instagram_business_account")
        print(f"Page: {p['name']} ({p['id']}) -> IG: {ig}")
        if ig:
            env["IG_USER_ID"] = ig["id"]
            env["META_PAGE_TOKEN"] = p["access_token"]
            env["IG_USERNAME"] = ig.get("username", "")
    if "IG_USER_ID" not in env:
        raise SystemExit("ما لقيت حساب إنستقرام مربوط بأي صفحة فيسبوك")
    save_env(env)
    print("تم الحفظ في .env ✅")


def daily():
    env = load_env()
    token = env.get("META_SYSTEM_TOKEN") or env.get("META_PAGE_TOKEN") or env.get("META_USER_TOKEN")
    ig = env.get("IG_USER_ID")
    if not (token and ig):
        raise SystemExit("شغل --setup أول")

    today = dt.date.today()
    since = int(dt.datetime.combine(today - dt.timedelta(days=1), dt.time()).timestamp())
    until = int(dt.datetime.combine(today, dt.time()).timestamp())

    profile = get(ig, token, fields="username,followers_count,follows_count,media_count")

    acct = {}
    for metric in ["reach", "profile_views", "website_clicks", "accounts_engaged",
                   "total_interactions", "likes", "comments", "shares", "saves", "replies",
                   "follows_and_unfollows", "profile_links_taps", "views"]:
        try:
            r = get(f"{ig}/insights", token, metric=metric, period="day",
                    metric_type="total_value", since=since, until=until)
            for m in r.get("data", []):
                tv = m.get("total_value", {})
                acct[metric] = tv.get("breakdowns") or tv.get("value")
        except SystemExit as e:
            acct[metric] = f"n/a ({e})"

    media = get(f"{ig}/media", token, limit=10,
                fields="id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count")
    posts = []
    for m in media.get("data", []):
        mets = "reach,saved,shares,total_interactions,views"
        try:
            ins = get(f"{m['id']}/insights", token, metric=mets)
            m["insights"] = {i["name"]: i["values"][0]["value"] for i in ins.get("data", [])}
        except SystemExit as e:
            m["insights"] = f"n/a ({e})"
        m["caption"] = (m.get("caption") or "")[:80]
        posts.append(m)

    stories = get(f"{ig}/stories", token, fields="id,media_type,timestamp,permalink")
    for s in stories.get("data", []):
        try:
            ins = get(f"{s['id']}/insights", token, metric="reach,replies,navigation,shares,views")
            s["insights"] = {i["name"]: i["values"][0]["value"] for i in ins.get("data", [])}
        except SystemExit as e:
            s["insights"] = f"n/a ({e})"

    snap = {"date": str(today), "profile": profile, "account_yesterday": acct,
            "recent_media": posts, "live_stories": stories.get("data", [])}
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{today}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2)

    print(f"@{profile.get('username')} | متابعين {profile.get('followers_count')} | بوستات {profile.get('media_count')}")
    for k, v in acct.items():
        print(f"  {k}: {v}")
    print(f"ستوريات شغالة: {len(snap['live_stories'])}")
    print(f"انحفظ: {path}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    setup() if "--setup" in sys.argv else daily()
