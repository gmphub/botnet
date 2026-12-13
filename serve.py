#!/usr/bin/env python3
"""Local dashboard server: static files + the actions the dashboard buttons call.
Only listens on this computer (localhost, IPv4 and IPv6)."""
import json, os, socket, subprocess, sys, threading, datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
PORT = int(os.environ.get("PORT", "8765"))
CAL = "content/calendar.json"
LOCK = threading.Lock()

def load_cal():
    with open(CAL, encoding="utf-8") as f: return json.load(f)

def save_cal(cal):
    tmp = CAL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(cal, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CAL)

def run(cmd, timeout=600):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()

def find_post(cal, pid):
    return next((p for p in cal["posts"] if p["id"] == pid), None)

def do_publish(date, lang, channels, dry):
    py = sys.executable
    log = []
    if not dry:
        # media must be public before Instagram/Facebook fetch it
        run(["git", "add", "out", CAL])
        rc, out = run(["git", "commit", "-m", f"publish {lang} {date}"])
        rc, out = run(["git", "push", "origin", "HEAD:main"])
        if rc != 0: return {"ok": False, "message": "Could not upload the media.", "detail": out}
    cmd = [py, "publish.py", "run", "--lang", lang, "--date", date, "--channels", ",".join(channels)]
    if dry: cmd.append("--dry-run")
    rc, out = run(cmd)
    if not dry:
        run(["git", "add", "state"]); run(["git", "commit", "-m", f"state {date}"]); run(["git", "push", "origin", "HEAD:main"])
    if "Missing env vars" in out:
        return {"ok": False, "output": "Instagram/Facebook access is not set up yet. Ask your assistant to refresh the connection."}
    return {"ok": rc == 0, "output": out}

class H(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header("Cache-Control", "no-store"); super().end_headers()
    def reply(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        origin = self.headers.get("Origin")
        if host not in ("localhost", "127.0.0.1", "::1") or (origin and origin.split("//")[-1].rsplit(":", 1)[0].strip("[]") not in ("localhost", "127.0.0.1", "::1")):
            return self.reply(403, {"ok": False, "message": "Not allowed"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except Exception:
            return self.reply(400, {"ok": False, "message": "Bad request"})
        with LOCK:
            try:
                if self.path == "/api/approve":
                    cal = load_cal(); p = find_post(cal, body.get("id"))
                    if not p: return self.reply(404, {"ok": False, "message": "Post not found"})
                    p["approved"] = bool(body.get("approved")); save_cal(cal)
                    return self.reply(200, {"ok": True, "approved": p["approved"]})
                if self.path == "/api/caption":
                    cal = load_cal(); p = find_post(cal, body.get("id"))
                    cap = (body.get("caption") or "").strip()
                    if not p or not cap: return self.reply(400, {"ok": False, "message": "Caption is empty"})
                    p["caption"] = cap; save_cal(cal)
                    return self.reply(200, {"ok": True, "caption": cap})
                if self.path == "/api/publish":
                    chans = [c for c in body.get("channels", []) if c in ("instagram", "facebook")]
                    date, lang = body.get("date"), body.get("lang", "pt")
                    if not chans or not date: return self.reply(400, {"ok": False, "message": "Pick a date and a channel"})
                    datetime.date.fromisoformat(date)
                    return self.reply(200, do_publish(date, lang, chans, bool(body.get("dry_run"))))
            except Exception as e:
                return self.reply(500, {"ok": False, "message": str(e)})
        self.reply(404, {"ok": False, "message": "Unknown action"})

class V6(ThreadingHTTPServer):
    address_family = socket.AF_INET6
    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        super().server_bind()

if __name__ == "__main__":
    servers = [ThreadingHTTPServer(("127.0.0.1", PORT), H)]
    try: servers.append(V6(("::1", PORT), H))
    except OSError: pass
    for s in servers[1:]: threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f"Dashboard on http://localhost:{PORT}/dashboard/", flush=True)
    servers[0].serve_forever()
