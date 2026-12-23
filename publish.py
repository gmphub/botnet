#!/usr/bin/env python3
"""Daily publisher.
  python publish.py run --lang it [--date YYYY-MM-DD] [--dry-run]
  python publish.py approve 2026-12        # approves every post of that month
Config: variables from the BOT_ENV secret (KEY=VALUE lines) or from a local .env file.
Only approved posts are published. Results are logged in state/published.json."""

import datetime, json, os, sys, time

G = "https://graph.facebook.com/" + os.environ.get("GRAPH_VERSION", "v21.0")
CAL, STATE = "content/calendar.json", "state/published.json"


def load_env():
    raw = os.environ.get("BOT_ENV") or (
        open(".env").read() if os.path.exists(".env") else ""
    )
    for line in raw.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def req(method, url, **kw):
    import requests

    r = requests.request(method, url, timeout=120, **kw)
    if not r.ok:
        raise RuntimeError(
            f"{method} {url.split('?')[0]} -> {r.status_code}: {r.text[:300]}"
        )
    return r.json() if r.text else {}


def env(name, lang):
    return os.environ[f"{name}_{lang.upper()}"]


REQUIRED_BY_CHANNEL = {
    "instagram": ["IG_USER_ID", "IG_TOKEN"],
    "facebook": ["FB_PAGE_ID", "FB_PAGE_TOKEN"],
    "tiktok": ["TIKTOK_KEY", "TIKTOK_SECRET", "TIKTOK_REFRESH"],
}


def post_channels(posts, allowed=None):
    """Return the set of channels needed for the given posts."""
    channels = set()
    allowed = set(allowed) if allowed else None
    for p in posts:
        targets = ["instagram", "facebook"]
        if p.get("format") == "reel":
            targets.append("tiktok")
        if allowed is not None:
            targets = [t for t in targets if t in allowed]
        channels.update(targets)
    return channels


def check_env(lang, posts=None, allowed=None):
    required = []
    for ch in post_channels(posts or [], allowed):
        required += REQUIRED_BY_CHANNEL[ch]
    required = list(dict.fromkeys(required))  # dedupe, keep order
    missing = [
        f"{name}_{lang.upper()}"
        for name in required
        if not os.environ.get(f"{name}_{lang.upper()}")
    ]
    if missing:
        raise SystemExit(
            "Missing env vars for "
            + lang
            + ": "
            + ", ".join(missing)
            + "\nFill them in .env (local) or GitHub BOT_ENV secret, then re-run."
        )


def text(p):
    return p["caption"] + "\n\n" + " ".join(p["hashtags"])


def media(p):
    base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    if p["format"] == "reel":
        return [f"{base}/out/{p['id']}/reel.mp4"]
    return [f"{base}/out/{p['id']}/slide_{i + 1}.jpg" for i in range(len(p["slides"]))]


def wait(cid, tok):
    for _ in range(40):
        s = req(
            "GET", f"{G}/{cid}", params={"fields": "status_code", "access_token": tok}
        ).get("status_code")
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {cid}: {s}")
        time.sleep(15)
    raise RuntimeError(f"container {cid}: timeout")


def instagram(p, lang):
    uid, tok, urls = env("IG_USER_ID", lang), env("IG_TOKEN", lang), media(p)
    if p["format"] == "reel":
        c = req(
            "POST",
            f"{G}/{uid}/media",
            data={
                "media_type": "REELS",
                "video_url": urls[0],
                "caption": text(p),
                "access_token": tok,
            },
        )["id"]
    else:
        kids = [
            req(
                "POST",
                f"{G}/{uid}/media",
                data={"image_url": u, "is_carousel_item": "true", "access_token": tok},
            )["id"]
            for u in urls
        ]
        for k in kids:
            wait(k, tok)
        c = req(
            "POST",
            f"{G}/{uid}/media",
            data={
                "media_type": "CAROUSEL",
                "children": ",".join(kids),
                "caption": text(p),
                "access_token": tok,
            },
        )["id"]
    wait(c, tok)
    return req(
        "POST", f"{G}/{uid}/media_publish", data={"creation_id": c, "access_token": tok}
    )


def facebook(p, lang):
    pid, tok, urls = env("FB_PAGE_ID", lang), env("FB_PAGE_TOKEN", lang), media(p)
    if p["format"] == "reel":
        return req(
            "POST",
            f"{G}/{pid}/videos",
            data={"file_url": urls[0], "description": text(p), "access_token": tok},
        )
    ids = [
        req(
            "POST",
            f"{G}/{pid}/photos",
            data={"url": u, "published": "false", "access_token": tok},
        )["id"]
        for u in urls
    ]
    return req(
        "POST",
        f"{G}/{pid}/feed",
        data={
            "message": text(p),
            "attached_media": json.dumps([{"media_fbid": i} for i in ids]),
            "access_token": tok,
        },
    )


def tiktok(
    p, lang
):  # uploads the video as a DRAFT; you tap "publish" in the TikTok app
    if p["format"] != "reel":
        return None
    tok = req(
        "POST",
        "https://open.tiktokapis.com/v2/oauth/token/",
        data={
            "client_key": env("TIKTOK_KEY", lang),
            "client_secret": env("TIKTOK_SECRET", lang),
            "grant_type": "refresh_token",
            "refresh_token": env("TIKTOK_REFRESH", lang),
        },
    )["access_token"]
    path = f"out/{p['id']}/reel.mp4"
    size = os.path.getsize(path)
    init = req(
        "POST",
        "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": size,
                "total_chunk_count": 1,
            }
        },
    )["data"]
    with open(path, "rb") as f:
        req(
            "PUT",
            init["upload_url"],
            data=f.read(),
            headers={
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes 0-{size - 1}/{size}",
            },
        )
    return init


def main():
    load_env()
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    cal = json.load(open(CAL, encoding="utf-8"))
    if cmd == "approve":
        n = 0
        for p in cal["posts"]:
            if p["date"].startswith(sys.argv[2]):
                p["approved"] = True
                n += 1
        json.dump(cal, open(CAL, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"approved {n} posts")
        return
    if cmd != "run":
        sys.exit(__doc__)
    load_env()
    arg = lambda k, d=None: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    lang, day, dry = (
        arg("--lang"),
        arg("--date", datetime.date.today().isoformat()),
        "--dry-run" in sys.argv,
    )
    only = {
        x.strip().lower()
        for x in (arg("--channels", "instagram,facebook,tiktok") or "").split(",")
        if x.strip()
    }
    lang_posts = [p for p in cal["posts"] if p["lang"] == lang and p["date"] == day]
    check_env(lang, lang_posts, only)
    if lang == "pt":
        extra = []
        if "instagram" in only or "instagram-fluencia" in only:
            extra += ["IG_USER_ID_IT", "IG_TOKEN_IT"]
        if "facebook" in only or "facebook-fluencia" in only:
            extra += ["FB_PAGE_ID_IT", "FB_PAGE_TOKEN_IT"]
        missing_extra = [n for n in extra if not os.environ.get(n)]
        if missing_extra:
            raise SystemExit(
                "Missing env vars for fluencia.it: " + ", ".join(missing_extra)
            )
    os.makedirs("state", exist_ok=True)
    done = json.load(open(STATE)) if os.path.exists(STATE) else {}
    ids = (
        json.load(open("state/media_ids.json"))
        if os.path.exists("state/media_ids.json")
        else {}
    )
    failed = False
    try:
        from zoneinfo import ZoneInfo

        today_brt = (
            datetime.datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
        )
    except Exception:
        today_brt = datetime.date.today().isoformat()
    for p in cal["posts"]:
        if p["lang"] != lang or p["date"] != day:
            continue
        # One post per day: never publish a post before its calendar date.
        if day > today_brt:
            print(
                f"skip {p['id']}: scheduled for {day}, not due yet (today {today_brt} BRT)"
            )
            continue
        if not p.get("approved"):
            print(f"skip {p['id']}: not approved")
            continue
        targets = [("instagram", instagram, lang), ("facebook", facebook, lang)]
        if lang == "pt":
            targets += [
                ("instagram-fluencia", instagram, "it"),
                ("facebook-fluencia", facebook, "it"),
            ]
        targets.append(("tiktok", tiktok, lang))
        for name, fn, tlang in targets:
            base = name.split("-")[0]
            wanted = (
                name in only
                or (name + "-pt") in only
                or (
                    name != "tiktok"
                    and base in only
                    and (base + "-pt") not in only
                    and (base + "-fluencia") not in only
                )
            )
            if not wanted:
                continue
            key = f"{p['id']}:{name}"
            if key in done:
                continue
            if dry:
                print("DRY", key, media(p))
                continue
            try:
                res = fn(p, tlang)
            except Exception as e:
                print("FAIL", key, e)
                failed = True
                continue
            if res is not None:
                done[key] = datetime.datetime.utcnow().isoformat()
                print("OK", key)
                json.dump(done, open(STATE, "w"), indent=2)
                if name != "tiktok" and isinstance(res, dict):
                    ids[key] = {
                        "id": res.get("id") or res.get("post_id"),
                        "ts": done[key],
                    }
                    json.dump(ids, open("state/media_ids.json", "w"), indent=2)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
