"""
Yummy Healthyi BH — الحارس 🛡️ (Claude Code hook)

PreToolUse:
  - يمنع أي كتابة على Meta Graph API (نشر/إرسال/تعليق) من الشل.
  - أي ضغطة/كتابة بالمتصفح فيها كلمة نشر/إرسال/جدولة/دفع → يطلب موافقة بو زينب.
  - حذف ملفات brain/ أو data/ → يطلب موافقة.
PostToolUse (Write/Edit على content/ أو brain/campaign-*):
  - ادعاء صحي جنب منتج جوكلت → يرجّع الشغل لـ Claude يصلحه.
  - سعر مو من الأسعار المعتمدة → تنبيه.

ما يقدر يشوف الضغطات بالإحداثيات بس (click على x,y) — عشان جذي القاعدة بـ CLAUDE.md تبقى.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PUBLISH_WORDS = re.compile(
    r"\b(publish|post now|share now|schedule|send|boost|promote|pay|checkout|place order|submit)\b"
    r"|نشر|انشر|مشاركة|شارك الآن|جدولة|جدول|إرسال|ارسال|أرسل|ترويج|دفع|ادفع",
    re.I)


def cfg():
    try:
        return json.load(open(os.path.join(ROOT, "data", "monitor-config.json"), encoding="utf-8"))
    except Exception:
        return {}


def pre(tool, inp):
    blob = json.dumps(inp, ensure_ascii=False)
    if tool == "Bash":
        cmd = inp.get("command", "")
        if "graph.facebook.com" in cmd or "graph.instagram.com" in cmd:
            if re.search(r"-X\s*(POST|DELETE)|--data|\s-d\s|-F\s|media_publish|/messages|/comments|requests\.post|requests\.delete", cmd, re.I):
                return "deny", "🛡️ الحارس: الكتابة على API الإنستقرام/فيسبوك ممنوعة. السكربتات قراءة فقط — النشر يصير من Business Suite بموافقة بو زينب."
        if re.search(r"\b(rm|del|rmdir|Remove-Item)\b", cmd) and re.search(r"brain|data[/\\]|orders\.csv|decisions-log|\.env", cmd):
            return "ask", "🛡️ الحارس: هذا حذف لملفات العقل أو البيانات — يحتاج موافقة بو زينب."
        return None, None
    if "browser" in tool.lower() or "chrome" in tool.lower() or tool.startswith("mcp__remote-devices__computer"):
        if PUBLISH_WORDS.search(blob):
            return "ask", "🛡️ الحارس: هالخطوة شكلها نشر/إرسال/جدولة/دفع — بو زينب لازم يوافق قبل."
    return None, None


def post(tool, inp):
    path = inp.get("file_path") or inp.get("path") or ""
    p = path.replace("\\", "/")
    if not re.search(r"/content/|/brain/campaign-|captions|/brain/marketing|/brain/sales", p):
        return None
    try:
        text = open(path, encoding="utf-8").read()
    except Exception:
        return None
    c = cfg()
    bad = [w.lower() for w in c.get("non_healthy_products", [])]
    claims = [w.lower() for w in c.get("health_claims", [])]
    problems = []
    # فقرة = بلوك بين سطرين فاضيين
    for para in re.split(r"\n\s*\n", text):
        low = para.lower()
        if "مو صحي" in low or "ما يتسوّق كصحي" in low or "ليس صحي" in low:
            continue
        hp = [w for w in bad if w in low]
        hc = [w for w in claims if re.search(r"(?<!\w)(?:وال|بال|ال|و|ب|لل)?" + re.escape(w) + r"(?!\w)", low)]
        if hp and hc and "جرانولا" not in low:
            problems.append(f"ادعاء صحي ({', '.join(hc)}) جنب منتج مو صحي ({', '.join(hp)}): «{para.strip()[:80]}»")
    allowed = {float(v) for v in c.get("approved_prices_bd", {}).values()}
    if allowed:
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:د\.?\s?ب|BD|دينار)", text, re.I):
            v = float(m.group(1))
            if v not in allowed:
                problems.append(f"سعر {m.group(0)} مو من الأسعار المعتمدة بـ data/monitor-config.json — تأكد منه")
    if problems:
        return "🛡️ الحارس لقى مشاكل في " + os.path.basename(path) + ":\n- " + "\n- ".join(problems) + \
               "\nصلّحها، أو إذا متأكد إنها صح وضّح لبو زينب ليش."
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    event = data.get("hook_event_name")
    tool = data.get("tool_name", "")
    inp = data.get("tool_input", {}) or {}
    if event == "PreToolUse":
        decision, reason = pre(tool, inp)
        if decision:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                     "permissionDecision": decision,
                                                     "permissionDecisionReason": reason}}, ensure_ascii=False))
    elif event == "PostToolUse":
        msg = post(tool, inp)
        if msg:
            print(json.dumps({"decision": "block", "reason": msg}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    main()
