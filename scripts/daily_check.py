"""
Yummy Healthyi BH — المراقب اليومي 👁️

يشيك على كل شي مرة وحدة ويطلع تقرير قصير:
  1. يسحب أرقام الإنستقرام (ig_insights.py) ويقارنها بمتوسط الأيام اللي طافت
  2. يوم فيه محتوى؟ يتأكد إن الستوريات والبوستات نزلت فعلاً
  3. رسايل الدايركت اللي ما انرد عليها
  4. طلبات اليوم مقابل الطاقة (15 بوكس)
  5. المواسم الجاية
  6. القرارات اللي جا وقت مراجعتها

التشغيل:
  python scripts/daily_check.py              -> يسحب الأرقام + يطلع التقرير
  python scripts/daily_check.py --no-fetch   -> بدون سحب (يستخدم آخر ملف موجود)

التقرير ينحفظ في data/daily/YYYY-MM-DD.md
قراءة فقط — ما ينشر ولا يرسل ولا يعدل أي شي برا المشروع.
"""
import csv
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "data", "monitor-config.json"), encoding="utf-8"))
BH = dt.timezone(dt.timedelta(hours=3))
API = "https://graph.facebook.com/v23.0"


def load_env():
    env = {}
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def api_get(path, token, **params):
    params["access_token"] = token
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def num(v):
    return v if isinstance(v, (int, float)) else None


def parse_ts(s):
    # "2026-12-03T17:01:29+0000"
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").astimezone(BH)


# ---------- 1. الإنستقرام ----------
def check_instagram(today, alerts, lines, fetch):
    if fetch:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "ig_insights.py")],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            alerts.append(f"🔴 سحب أرقام الإنستقرام فشل: {(r.stderr or r.stdout).strip()[-200:]}")

    files = sorted(glob.glob(os.path.join(ROOT, "data", "insights", "*.json")))
    if not files:
        alerts.append("🔴 ما في أي ملف أرقام إنستقرام")
        return None
    latest = json.load(open(files[-1], encoding="utf-8"))
    if latest.get("date") != str(today):
        alerts.append(f"🟡 آخر أرقام إنستقرام قديمة ({latest.get('date')})")

    acct = latest.get("account_yesterday", {})
    prof = latest.get("profile", {})
    lines.append("## 📱 الإنستقرام (أمس)")
    lines.append(f"- المتابعين: **{prof.get('followers_count')}**")

    prev = [json.load(open(f, encoding="utf-8")) for f in files[:-1][-7:]]
    for key, label in [("reach", "الريتش"), ("profile_views", "زيارات البروفايل"),
                       ("total_interactions", "التفاعل"), ("views", "المشاهدات")]:
        cur = num(acct.get(key))
        olds = [num(p.get("account_yesterday", {}).get(key)) for p in prev]
        olds = [o for o in olds if o is not None]
        if cur is None:
            lines.append(f"- {label}: غير متوفر")
            continue
        if olds:
            avg = sum(olds) / len(olds)
            ch = (cur - avg) / avg * 100 if avg else 0
            arrow = "⬆️" if ch > 0 else "⬇️"
            lines.append(f"- {label}: **{cur}** ({arrow} {ch:+.0f}% عن متوسط {len(olds)} أيام)")
            if key == "reach" and ch <= -CFG["alerts"]["reach_drop_pct"]:
                alerts.append(f"🟡 الريتش نازل {ch:.0f}% عن المتوسط — شيك المحتوى وأوقات النشر")
        else:
            lines.append(f"- {label}: **{cur}** (ما في أيام قبل للمقارنة)")

    # المحتوى المنشور اليوم
    content_dir = os.path.join(ROOT, "content", str(today))
    posts_today = [m for m in latest.get("recent_media", []) if parse_ts(m["timestamp"]).date() == today]
    stories_today = [s for s in latest.get("live_stories", []) if parse_ts(s["timestamp"]).date() == today]
    lines.append(f"- نزل اليوم: {len(posts_today)} بوست/ريل، {len(stories_today)} ستوري")
    if os.path.isdir(content_dir):
        planned = os.listdir(content_dir)
        if any(n.startswith("story") for n in planned) and not stories_today:
            alerts.append("🔴 اليوم فيه ستوريات مجهزة بس **ما نزلت ولا ستوري** — شيك الجدولة")
        if any(n.startswith(("post", "reel")) for n in planned) and not posts_today:
            alerts.append("🟡 اليوم فيه بوست/ريل مجهز بس ما نزل للحين — شيك الجدولة")
    return latest


# ---------- 2. الدايركت ----------
def check_dms(alerts, lines):
    env = load_env()
    token = env.get("META_SYSTEM_TOKEN") or env.get("META_PAGE_TOKEN")
    page = env.get("FB_PAGE_ID") or CFG.get("facebook_page_id")
    our = (env.get("IG_USERNAME") or "yummyhealthyi_bh").lower()
    lines.append("\n## 💬 الدايركت")
    if not token:
        lines.append("- ما في توكن — ما قدرت أشيك")
        return
    try:
        r = api_get(f"{page}/conversations", token, platform="instagram", limit=25,
                    fields="updated_time,participants,messages.limit(1){from,created_time,message}")
    except Exception as e:
        lines.append(f"- ما قدرت أشيك على الرسايل ({str(e)[:120]})")
        return
    now = dt.datetime.now(BH)
    limit_h = CFG["alerts"]["unanswered_dm_hours"]
    waiting = []
    for c in r.get("data", []):
        msgs = c.get("messages", {}).get("data", [])
        if not msgs:
            continue
        last = msgs[0]
        sender = (last.get("from", {}).get("username") or "").lower()
        if sender and sender != our:
            age = (now - parse_ts(last["created_time"])).total_seconds() / 3600
            waiting.append((age, sender, (last.get("message") or "")[:60]))
    if not waiting:
        lines.append("- كل الرسايل منرد عليها ✅")
    for age, who, msg in sorted(waiting, reverse=True):
        lines.append(f"- ⏳ @{who} — من {age:.0f} ساعة: «{msg}»")
        if age >= limit_h:
            alerts.append(f"🔴 @{who} ينتظر رد من {age:.0f} ساعة")


# ---------- 3. الطلبات ----------
def read_orders():
    path = os.path.join(ROOT, "data", "orders.csv")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r.get("date")]


def check_orders(today, alerts, lines):
    orders = [o for o in read_orders() if (o.get("status") or "").strip() != "ملغي"]
    cap = CFG["capacity_boxes_per_day"]
    qty = lambda rows: sum(float(r.get("qty") or 0) for r in rows)
    money = lambda rows: sum(float(r.get("qty") or 0) * float(r.get("unit_price") or 0) for r in rows)
    t = [o for o in orders if o["date"] == str(today)]
    week = [o for o in orders if today - dt.timedelta(days=6) <= dt.date.fromisoformat(o["date"]) <= today]
    month = [o for o in orders if o["date"][:7] == str(today)[:7]]
    lines.append("\n## 🧾 الطلبات")
    if not orders:
        lines.append("- ما في طلبات مسجلة للحين — سجّل كل طلب بـ `/order` عشان العقل يقدر يحلل")
        return
    lines.append(f"- اليوم: {len(t)} طلب، {qty(t):.0f} بوكس من {cap} ({qty(t)/cap*100:.0f}% من الطاقة)")
    lines.append(f"- آخر 7 أيام: {len(week)} طلب — {money(week):.1f} د.ب")
    lines.append(f"- هالشهر: {len(month)} طلب — {money(month):.1f} د.ب")
    if qty(t) >= cap:
        alerts.append(f"🔴 طلبات اليوم ({qty(t):.0f} بوكس) وصلت أو عدت الطاقة ({cap}) — لا تقبل أكثر لنفس اليوم")
    elif qty(t) >= cap * CFG["alerts"]["capacity_warn_pct"] / 100:
        alerts.append(f"🟡 طلبات اليوم قربت من الطاقة ({qty(t):.0f}/{cap})")
    unknown = [o for o in week if not (o.get("source") or "").strip()]
    if unknown:
        alerts.append(f"🟡 {len(unknown)} طلب هالأسبوع بدون «من وين عرفتنا» — اسأل العميل")


# ---------- 4. المواسم ----------
def check_seasons(today, alerts, lines):
    warn = CFG["alerts"]["season_warn_days"]
    lines.append("\n## 📅 المواسم الجاية")
    upcoming = []
    for s in CFG["seasons"]:
        d = (dt.date.fromisoformat(s["date"]) - today).days
        if 0 <= d <= 120:
            upcoming.append((d, s["name"]))
    for d, name in sorted(upcoming)[:4]:
        lines.append(f"- {name}: باقي **{d}** يوم")
        if d <= warn:
            camp = glob.glob(os.path.join(ROOT, "brain", "campaign-*.md"))
            if d > 14 and not camp:
                alerts.append(f"🟡 {name} بعد {d} يوم وما في ملف حملة")
            elif d <= 14:
                alerts.append(f"🟢 {name} بعد {d} يوم — وقت التنفيذ")


# ---------- 5. القرارات ----------
def check_decisions(today, alerts, lines):
    path = os.path.join(ROOT, "brain", "decisions-log.md")
    txt = open(path, encoding="utf-8").read()
    sec = txt.split("## 🔁 متابعة القرارات", 1)
    lines.append("\n## ⚖️ قرارات تحتاج مراجعة")
    if len(sec) < 2:
        lines.append("- ما في قسم متابعة")
        return
    due = []
    for row in sec[1].splitlines():
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 6 or not re.match(r"\d{4}-\d{2}-\d{2}", cells[4] or ""):
            continue
        if dt.date.fromisoformat(cells[4]) <= today and cells[5] in ("", "⏳"):
            due.append(cells[1])
    if not due:
        lines.append("- ما في شي مستحق اليوم ✅")
    for d in due:
        lines.append(f"- 🔁 {d}")
        alerts.append(f"🟡 جا وقت مراجعة قرار: {d}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    today = dt.datetime.now(BH).date()
    alerts, lines = [], []
    check_instagram(today, alerts, lines, fetch="--no-fetch" not in sys.argv)
    check_dms(alerts, lines)
    check_orders(today, alerts, lines)
    check_seasons(today, alerts, lines)
    check_decisions(today, alerts, lines)

    head = [f"# تقرير {today} — Yummy Healthyi", ""]
    head.append("## 🚨 يحتاجك" if alerts else "## ✅ كل شي تمام — ما في شي يحتاجك")
    head += [f"- {a}" for a in sorted(alerts)] + [""]
    report = "\n".join(head + lines) + "\n"

    out = os.path.join(ROOT, "data", "daily", f"{today}.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(report)
    print(report)
    print(f"انحفظ: {out}")


if __name__ == "__main__":
    main()
