"""
Yummy Healthyi BH — تحليل الأسبوع 🧠 (من الريتش للطلب)

  ريتش ← زيارات البروفايل ← طلبات ← فلوس
ويوضح وين الناس توقف، ومن وين تجي الطلبات، وأي منتج يمشي.

التشغيل:  python scripts/weekly_funnel.py [--days 7]
التقرير:  data/weekly/YYYY-MM-DD.md
"""
import collections
import csv
import datetime as dt
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BH = dt.timezone(dt.timedelta(hours=3))


def num(v):
    return v if isinstance(v, (int, float)) else 0


def window(days, end):
    return end - dt.timedelta(days=days - 1), end


def insights_sum(start, end):
    tot = collections.Counter()
    n = 0
    for f in glob.glob(os.path.join(ROOT, "data", "insights", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        # أرقام الملف = أرقام اليوم اللي قبله
        day = dt.date.fromisoformat(d["date"]) - dt.timedelta(days=1)
        if start <= day <= end:
            n += 1
            for k, v in d.get("account_yesterday", {}).items():
                tot[k] += num(v)
    return tot, n


def orders_in(start, end):
    path = os.path.join(ROOT, "data", "orders.csv")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r.get("date")]
    return [r for r in rows if start <= dt.date.fromisoformat(r["date"]) <= end
            and (r.get("status") or "").strip() != "ملغي"]


def pct(a, b):
    return f"{a / b * 100:.1f}%" if b else "—"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
    today = dt.datetime.now(BH).date()
    s, e = window(days, today)
    ps, pe = window(days, s - dt.timedelta(days=1))

    ins, n_days = insights_sum(s, e)
    pins, _ = insights_sum(ps, pe)
    orders, porders = orders_in(s, e), orders_in(ps, pe)
    rev = lambda rs: sum(float(r.get("qty") or 0) * float(r.get("unit_price") or 0) for r in rs)

    L = [f"# تحليل الأسبوع {s} → {e}", f"(أيام فيها أرقام إنستقرام: {n_days} من {days})", ""]
    L.append("## 🔻 القمع")
    L.append("| المرحلة | هالأسبوع | الأسبوع اللي طاف | التحويل |")
    L.append("|---|---|---|---|")
    L.append(f"| الريتش | {ins['reach']} | {pins['reach']} | — |")
    L.append(f"| زيارات البروفايل | {ins['profile_views']} | {pins['profile_views']} | {pct(ins['profile_views'], ins['reach'])} من الريتش |")
    L.append(f"| الطلبات | {len(orders)} | {len(porders)} | {pct(len(orders), ins['profile_views'])} من الزيارات |")
    L.append(f"| المبيعات (د.ب) | {rev(orders):.1f} | {rev(porders):.1f} | متوسط الطلب {rev(orders)/len(orders):.1f} |" if orders
             else f"| المبيعات (د.ب) | 0 | {rev(porders):.1f} | — |")

    L.append("\n## 🩺 التشخيص (أوتوماتيكي — العقل يكمل عليه)")
    if ins["reach"] == 0:
        L.append("- ما في أرقام ريتش كافية — شغّل daily_check كل يوم")
    elif ins["profile_views"] / max(ins["reach"], 1) < 0.03:
        L.append("- ⚠️ الناس تشوف المحتوى بس ما تدخل البروفايل → المحتوى ما يحمّس كفاية أو ما فيه سبب للدخول (سعر/عرض/سؤال)")
    if ins["profile_views"] and len(orders) / ins["profile_views"] < 0.02:
        L.append("- ⚠️ يدخلون البروفايل بس ما يطلبون → البايو/الهايلايت/الأسعار/طريقة الطلب مو واضحة كفاية")
    if not orders:
        L.append("- ⚠️ ما في طلبات مسجلة — بدون سجل الطلبات ما نقدر نعرف شنو يجيب فلوس")

    for col, title in [("source", "📣 من وين جت الطلبات"), ("product", "🍫 أكثر المنتجات"),
                       ("area", "📍 المناطق"), ("customer_type", "🔁 جديد ولا متكرر")]:
        c = collections.Counter((r.get(col) or "غير معروف").strip() or "غير معروف" for r in orders)
        if c:
            L.append(f"\n## {title}")
            for k, v in c.most_common():
                L.append(f"- {k}: {v}")

    L.append("\n## 🏆 أفضل محتوى (آخر 10 بوستات)")
    files = sorted(glob.glob(os.path.join(ROOT, "data", "insights", "*.json")))
    if files:
        media = json.load(open(files[-1], encoding="utf-8")).get("recent_media", [])
        scored = [(num((m.get("insights") or {}).get("reach") if isinstance(m.get("insights"), dict) else 0),
                   m.get("media_product_type"), m.get("timestamp", "")[:10], (m.get("caption") or "")[:40].replace("\n", " "))
                  for m in media]
        for r, t, d, c in sorted(scored, reverse=True)[:5]:
            L.append(f"- {d} {t} — ريتش {r}: {c}")

    out = os.path.join(ROOT, "data", "weekly", f"{today}.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    report = "\n".join(L) + "\n"
    open(out, "w", encoding="utf-8").write(report)
    print(report)
    print(f"انحفظ: {out}")


if __name__ == "__main__":
    main()
