#!/usr/bin/env python3
"""Local dashboard server: static files + the actions the dashboard buttons call.
Only listens on this computer (localhost, IPv4 and IPv6)."""

import json, os, socket, subprocess, sys, threading, datetime
from zoneinfo import ZoneInfo
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
PORT = int(os.environ.get("PORT", "8765"))
CAL = "content/calendar.json"
LOCK = threading.Lock()


def load_cal():
    with open(CAL, encoding="utf-8") as f:
        return json.load(f)


def save_cal(cal):
    tmp = CAL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cal, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CAL)


def run(cmd, timeout=600):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def find_post(cal, pid):
    return next((p for p in cal["posts"] if p["id"] == pid), None)


def _sync_state_from_main():
    """Merge the cloud's published-state (origin/main) into our local files.

    The GitHub Actions runs record published keys on main. Local publishes
    must never overwrite those - merging keeps both sides' keys."""
    run(["git", "fetch", "origin", "main"])
    for name in ("published.json", "media_ids.json"):
        path = os.path.join("state", name)
        try:
            remote = json.loads(run(["git", "show", f"origin/main:{path}"])[1] or "{}")
        except Exception:
            remote = {}
        try:
            local = json.load(open(path, encoding="utf-8"))
        except Exception:
            local = {}
        merged = dict(remote)
        merged.update(local)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(merged, f, indent=2)
        except Exception as e:
            print(f"state sync {name} failed:", e, flush=True)


def _commit_push(msg):
    rc, out = run(["git", "commit", "-m", msg])
    rc, out = run(["git", "push", "origin", "HEAD:main"])
    if rc != 0:
        # Remote moved (e.g. a cloud run committed state): rebase and retry.
        run(["git", "pull", "--rebase", "origin", "main"])
        rc, out = run(["git", "push", "origin", "HEAD:main"])
    return rc, out


def do_publish(date, lang, channels, dry):
    py = sys.executable
    log = []
    if not dry:
        _sync_state_from_main()
        # media must be public before Instagram/Facebook fetch it
        run(["git", "add", "out", CAL, "state"])
        rc, out = run(["git", "commit", "-m", f"publish {lang} {date}"])
        rc, out = _commit_push(f"publish {lang} {date}")
        if rc != 0:
            return {
                "ok": False,
                "message": "Could not upload the media.",
                "detail": out,
            }
    cmd = [
        py,
        "publish.py",
        "run",
        "--lang",
        lang,
        "--date",
        date,
        "--channels",
        ",".join(channels),
    ]
    if dry:
        cmd.append("--dry-run")
    rc, out = run(cmd)
    if not dry:
        _sync_state_from_main()
        run(["git", "add", "state"])
        run(["git", "commit", "-m", f"state {date}"])
        _commit_push(f"state {date}")
    if "Missing env vars" in out:
        return {
            "ok": False,
            "output": "Instagram/Facebook access is not set up yet. Ask your assistant to refresh the connection.",
        }
    return {"ok": rc == 0, "output": out}


# Best-time schedule in audience local time (America/Sao_Paulo, BRT).
# Sources: Sprout Social 2026 Instagram/Facebook best-times studies incl.
# education breakdowns, and Hootsuite/Critical Truth 2025-2027 analyses.
# Facebook: midday peaks Tue-Thu (education late morning-midday).
# Instagram: Mon 14-16h, Tue 13-19h, Wed 12-21h (peak 17h), Thu 12-14h,
# Fri 16h; weekends weakest (Sat 11h, Sun 12-15h least-bad windows).
SCHED_TZ = ZoneInfo("America/Sao_Paulo")
SLOTS = {
    "facebook": {
        0: (12, 0),
        1: (12, 0),
        2: (12, 0),
        3: (12, 0),
        4: (12, 0),
        5: (11, 0),
        6: (12, 0),
    },
    "instagram": {
        0: (15, 0),
        1: (15, 0),
        2: (17, 0),
        3: (13, 0),
        4: (16, 0),
        5: (11, 0),
        6: (12, 0),
    },
}


def _media_ready(p):
    if p["format"] == "reel":
        return os.path.exists(os.path.join("out", p["id"], "reel.mp4"))
    return os.path.exists(os.path.join("out", p["id"], "slide_1.jpg"))


def scheduler_tick():
    now = datetime.datetime.now(SCHED_TZ)
    today = now.date().isoformat()
    try:
        published = json.load(open("state/published.json", encoding="utf-8"))
    except Exception:
        published = {}
    cal = load_cal()
    for channel, by_weekday in SLOTS.items():
        hour, minute = by_weekday[now.weekday()]
        base_slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        # Fluencia accounts first, gmp_professorparticular 30 minutes later.
        for suffix, offset_min in (("-fluencia", 0), ("-pt", 30)):
            slot = base_slot + datetime.timedelta(minutes=offset_min)
            if now < slot:
                continue
            token = channel + suffix
            for p in cal["posts"]:
                if p["lang"] != "pt" or p["date"] != today or not p.get("approved"):
                    continue
                if (p["id"] + ":" + token) in published or not _media_ready(p):
                    continue
                print(
                    f"schedule: publishing {p['id']} to {token} (slot {slot:%H:%M} BRT)",
                    flush=True,
                )
                with LOCK:
                    fresh = find_post(load_cal(), p["id"])
                    if not fresh or not fresh.get("approved"):
                        continue
                    res = do_publish(today, "pt", [token], False)
                print(f"schedule: {p['id']} {token} -> {res}", flush=True)
                try:
                    published = json.load(
                        open("state/published.json", encoding="utf-8")
                    )
                except Exception:
                    published = {}


def scheduler_loop():
    while True:
        try:
            scheduler_tick()
        except Exception as e:
            print("schedule error:", e, flush=True)
        threading.Event().wait(30)


def _load_dotenv():
    env = dict(os.environ)
    try:
        for line in open(".env", encoding="utf-8"):
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    except OSError:
        pass
    return env


def _graph(url):
    try:
        with urllib.request.urlopen(url, timeout=40) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(body).get("error", {})
            raise RuntimeError(
                f"HTTP {e.code} code={err.get('code')}: {err.get('message')}"
            )
        except RuntimeError:
            raise
        except Exception:
            raise RuntimeError(f"HTTP {e.code}: {body[:200]}")


def _graph_get(base, path, params):
    return _graph(base + path + "?" + urllib.parse.urlencode(params))


def _parse_ts(s):
    try:
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None


def analytics_data():
    env = _load_dotenv()
    base = "https://graph.facebook.com/" + env.get("GRAPH_VERSION", "v21.0")
    ig_accounts = {
        "instagram": (env.get("IG_USER_ID_PT", ""), env.get("IG_TOKEN_PT", "")),
        "instagram-fluencia": (
            env.get("IG_USER_ID_IT", ""),
            env.get("IG_TOKEN_IT", ""),
        ),
    }
    fb_toks = {
        "facebook": env.get("FB_PAGE_TOKEN_PT", ""),
        "facebook-fluencia": env.get("FB_PAGE_TOKEN_IT", ""),
    }
    if not ig_accounts["instagram"][1] or not fb_toks["facebook"]:
        return {"ok": False, "message": "Meta connection not set up on this server."}
    try:
        published = json.load(open("state/published.json", encoding="utf-8"))
    except Exception:
        published = {}
    try:
        media_ids = json.load(open("state/media_ids.json", encoding="utf-8"))
    except Exception:
        media_ids = {}
    ig_media_by_platform = {}
    for plat, (uid, tok) in ig_accounts.items():
        lst = []
        if uid and tok:
            try:
                url = (
                    base
                    + f"/{uid}/media?"
                    + urllib.parse.urlencode(
                        {
                            "fields": "id,caption,timestamp,permalink,like_count,comments_count,media_type",
                            "limit": 100,
                            "access_token": tok,
                        }
                    )
                )
                for _ in range(3):
                    page = _graph(url)
                    lst += page.get("data", [])
                    url = (page.get("paging") or {}).get("next")
                    if not url:
                        break
            except Exception:
                lst = []
        ig_media_by_platform[plat] = lst
    out = {}
    for key, ts_str in published.items():
        post_id, _, platform = key.rpartition(":")
        published_dt = _parse_ts(ts_str)
        if published_dt is not None and published_dt.tzinfo is None:
            published_dt = published_dt.replace(tzinfo=datetime.timezone.utc)
        if platform in ig_media_by_platform:
            best, best_diff = None, None
            for m in ig_media_by_platform[platform]:
                mt = _parse_ts(m.get("timestamp", ""))
                if mt is None or published_dt is None:
                    continue
                if mt.tzinfo is None:
                    mt = mt.replace(tzinfo=datetime.timezone.utc)
                diff = abs((mt - published_dt).total_seconds())
                if best_diff is None or diff < best_diff:
                    best, best_diff = m, diff
            if best is not None and best_diff <= 600:
                out[key] = {
                    "likes": best.get("like_count"),
                    "comments": best.get("comments_count"),
                    "saves": None,
                    "reach": None,
                    "shares": None,
                    "permalink": best.get("permalink"),
                }
            else:
                out[key] = {"unavailable": True}
        elif platform in fb_toks:
            oid = (media_ids.get(key) or {}).get("id")
            if not oid:
                out[key] = {"unavailable": True}
                continue
            try:
                obj = _graph_get(
                    base,
                    "/" + str(oid),
                    {
                        "fields": "permalink,reactions.summary(true),comments.summary(true),shares",
                        "access_token": fb_toks[platform],
                    },
                )
                entry = {
                    "likes": (obj.get("reactions") or {})
                    .get("summary", {})
                    .get("total_count"),
                    "comments": (obj.get("comments") or {})
                    .get("summary", {})
                    .get("total_count"),
                    "shares": (obj.get("shares") or {}).get("count"),
                    "saves": None,
                    "reach": None,
                    "permalink": obj.get("permalink"),
                }
                try:
                    ins = _graph_get(
                        base,
                        "/" + str(oid) + "/insights",
                        {
                            "metric": "post_impressions_unique,post_engaged_users",
                            "access_token": fb_toks[platform],
                        },
                    )
                    vals = {
                        x.get("name"): (x.get("values") or [{}])[0].get("value")
                        for x in ins.get("data", [])
                    }
                    entry["reach"] = vals.get("post_impressions_unique")
                except Exception:
                    pass
                out[key] = entry
            except Exception:
                out[key] = {"unavailable": True}
    return {"ok": True, "entries": out}


class H(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def reply(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/analytics":
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            if host not in ("localhost", "127.0.0.1", "::1"):
                return self.reply(403, {"ok": False, "message": "Not allowed"})
            try:
                return self.reply(200, analytics_data())
            except Exception as e:
                return self.reply(500, {"ok": False, "message": str(e)})
        return super().do_GET()

    def do_POST(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        origin = self.headers.get("Origin")
        if host not in ("localhost", "127.0.0.1", "::1") or (
            origin
            and origin.split("//")[-1].rsplit(":", 1)[0].strip("[]")
            not in ("localhost", "127.0.0.1", "::1")
        ):
            return self.reply(403, {"ok": False, "message": "Not allowed"})
        try:
            body = json.loads(
                self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"
            )
        except Exception:
            return self.reply(400, {"ok": False, "message": "Bad request"})
        with LOCK:
            try:
                if self.path == "/api/approve":
                    cal = load_cal()
                    p = find_post(cal, body.get("id"))
                    if not p:
                        return self.reply(
                            404, {"ok": False, "message": "Post not found"}
                        )
                    p["approved"] = bool(body.get("approved"))
                    save_cal(cal)
                    # Sync the approval to main so the cloud (GitHub Actions)
                    # scheduler sees it even when this computer is off.
                    try:
                        run(["git", "fetch", "origin", "main"])
                        run(["git", "add", CAL])
                        run(["git", "commit", "-m", f"approve {p['id']}"])
                        rc, out = _commit_push(f"approve {p['id']}")
                        if rc != 0:
                            print("approve sync push failed:", out, flush=True)
                    except Exception as e:
                        print("approve sync failed:", e, flush=True)
                    return self.reply(200, {"ok": True, "approved": p["approved"]})
                if self.path == "/api/caption":
                    cal = load_cal()
                    p = find_post(cal, body.get("id"))
                    cap = (body.get("caption") or "").strip()
                    if not p or not cap:
                        return self.reply(
                            400, {"ok": False, "message": "Caption is empty"}
                        )
                    p["caption"] = cap
                    save_cal(cal)
                    return self.reply(200, {"ok": True, "caption": cap})
                if self.path == "/api/publish":
                    chans = [
                        c
                        for c in body.get("channels", [])
                        if c in ("instagram", "facebook")
                    ]
                    date, lang = body.get("date"), body.get("lang", "pt")
                    if not chans or not date:
                        return self.reply(
                            400, {"ok": False, "message": "Pick a date and a channel"}
                        )
                    datetime.date.fromisoformat(date)
                    return self.reply(
                        200, do_publish(date, lang, chans, bool(body.get("dry_run")))
                    )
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
    try:
        servers.append(V6(("::1", PORT), H))
    except OSError:
        pass
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    if os.environ.get("LOCAL_SCHEDULER") == "1":
        threading.Thread(target=scheduler_loop, daemon=True).start()
        print(
            "Local schedule active (America/Sao_Paulo): Facebook midday, Instagram afternoon per weekday.",
            flush=True,
        )
    else:
        print(
            "Cloud schedule active (GitHub Actions, America/Sao_Paulo); local scheduler off.",
            flush=True,
        )
    print(f"Dashboard on http://localhost:{PORT}/dashboard/", flush=True)
    servers[0].serve_forever()
