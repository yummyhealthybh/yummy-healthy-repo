"""
يستقبل كود الموافقة من ميتا على http://localhost:8765/callback ويبدله بتوكن ويحفظه في .env
(التوكن ما يطلع على الشاشة ولا ينرسل لأي مكان غير graph.facebook.com).
يشتغل مرة وحدة ويطفي نفسه.
"""
import http.server
import json
import os
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.path.join(ROOT, ".env")
APP_ID = "1216261800853944"
REDIRECT = "http://localhost:8765/callback"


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


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        code = (q.get("code") or [None])[0]
        if not code:
            self.send_response(400); self.end_headers(); self.wfile.write(b"no code"); return
        env = load_env()
        params = urllib.parse.urlencode({"client_id": APP_ID, "client_secret": env["META_APP_SECRET"],
                                         "redirect_uri": REDIRECT, "code": code})
        try:
            with urllib.request.urlopen(f"https://graph.facebook.com/v23.0/oauth/access_token?{params}") as r:
                data = json.load(r)
            env["META_SYSTEM_TOKEN"] = data["access_token"]
            save_env(env)
            msg, ok = "تم حفظ التوكن ✅ تقدر تسكر الصفحة", True
        except urllib.error.HTTPError as e:
            msg, ok = "خطأ: " + json.load(e).get("error", {}).get("message", ""), False
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<h1 dir=rtl style='font-family:sans-serif'>{msg}</h1>".encode())
        print("OK token saved" if ok else msg, flush=True)
        H.done = True


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "META_APP_SECRET" not in load_env():
        raise SystemExit("META_APP_SECRET missing in .env")
    srv = http.server.HTTPServer(("127.0.0.1", 8765), H)
    H.done = False
    print("listening on", REDIRECT, flush=True)
    while not H.done:
        srv.handle_request()
