# Handoff — Fluencia social bot

Last updated: 2026-12-13. Owner: single non-technical operator; the agent does all implementation, verification and running.

## What this is

Generates daily Portuguese social posts (carousel images or Reels), lets the owner approve them in a local dashboard, and publishes to Instagram + Facebook for the approved day. TikTok exists in code but has never published.

- Local project: `/Users/gmpintus/Work/A I/Claude/Social Networks/fluencia-social 2`
- Repo: `https://github.com/gmphub/botnet`, branch `main` (public, free tier)
- HEAD at handoff: `1ea3b7f` — working tree clean, pushed

## Hard rules from the owner

- The dashboard is the launch/approval ground. GitHub Actions is NOT the intended control surface; keep it secondary.
- Portuguese only for now. Italian is on hold until a real IT course exists. IT posts still live in `content/calendar.json` but are filtered out of the UI.
- No GitHub links, file names, or "run this command" instructions inside the dashboard — the owner clicks buttons, the bot does the work.
- No commands for the owner to run. No long explanations. One action at a time.
- Success = seen working in the running page/artifact, never "tests pass".
- Never commit real tokens. Local `.env` is gitignored; GitHub uses the `BOT_ENV` secret.

## Stack

Python 3.15 local (workflow pins 3.12), `pillow` + `requests`, `ffmpeg` at `/opt/homebrew/bin/ffmpeg`. No web framework, no DB.

```
content/calendar.json   post source (object with "posts" array)
dashboard/index.html    single-file UI (no build step)
render.py               builds out/<id>/ (carousel 1080x1350, reel 1080x1920)
publish.py              approve + publish + state log
state/published.json    {"<id>:<channel>": "<utc iso>"} dedupe/publish log
out/<id>/               slide_1..N.jpg or reel.mp4 (public media for the APIs)
assets/mascots/{dunka,dunkey,dunkid}/*.webp
.github/workflows/daily.yml
```

## Commands that matter

```bash
python3 render.py                       # skip existing output
python3 render.py pt-2026-12-10 --force # re-render one post
python3 publish.py approve 2026-12-10   # prefix match on date -> approved=true
python3 publish.py run --lang pt --date 2026-12-10 --dry-run
python3 publish.py run --lang pt --date 2026-12-10 --channels instagram,facebook
```

`publish.py run` skips unapproved posts, skips any `<id>:<channel>` already in `state/published.json`, auto-derives media URLs from `PUBLIC_BASE_URL`, and exits 1 if any channel fails. `check_env()` validates the env vars for that language and channel before publishing.

## Data shape

`content/calendar.json` → `{"posts": [...]}`, each post:

```json
{"id":"pt-2026-12-03","lang":"pt","date":"2026-12-03","format":"carousel|reel",
 "approved":true,"caption":"...","hashtags":["#..."],"tag":"ERROS COMUNS",
 "mascot":"dunka/teaching-at-chalkboard","slides":[{"title":"...","body":"..."}]}
```

Current state: 28 posts, dates 2026-12-03 → 2026-12-16, `it` + `pt`, all `approved: true`.

## Dashboard

`http://localhost:8765/dashboard/` — served from the project root, not from GitHub Pages. Open the folder directly (`/dashboard/`), assets are relative (`../content/`, `../out/`).

- Defaults to `pt` (`filterLang = 'pt'`), and the loader additionally filters `cal.posts` to `p.lang === 'pt'`, so IT material is invisible in the UI but still in the JSON.
- Day panels collapsed by default; each post card has a bottom chevron, an expandable details body, and a red Approve button.
- Carousels are real carousels: horizontal snap scroll, `‹ ›` buttons, `1 / 5` counter, clickable dots.
- Filters: social channel, week, day, plus dark/light toggle and loading/empty/error states.
- Known violation still open: two modal links point at `github.com/gmphub/botnet/...` (around lines 771 and 788 of `index.html`). Replace with in-page forms/actions.

### Serving it

`:8765` currently has no listener, and `/tmp/fluencia_serve.py` is gone (tmp cleared). Recreate a dual-stack server and start it detached:

- chdir to the project, then two `ThreadingHTTPServer`s on port 8765: `0.0.0.0` and `::` with `IPV6_V6ONLY=0`.
- `nohup python3 /tmp/fluencia_serve.py > /tmp/fluencia-server.log 2>&1 &`

`python3 -m http.server --bind 0.0.0.0` is not enough: macOS resolves `localhost` to `::1` first, so the browser gets `ERR_CONNECTION_REFUSED`. Verify with `lsof -nP -i:8765` (both families) and `curl -sI http://127.0.0.1:8765/dashboard/ http://[::1]:8765/dashboard/`. Cache-bust as `/dashboard/index.html?v=<timestamp>`.

## Render design (already agreed and applied)

- No top "Dunkey Family" pill.
- One bottom-left footer line: `fluencia.it • Inglês para Iniciantes • LINK NA BIO` (CTA in coral, underlined), kept above Instagram's caption zone.
- Re-rendered already: `out/pt-2026-12-10/slide_1..5.jpg` (carousel), `out/pt-2026-12-04/reel.mp4`.

## Publishing status

- Real success: `pt-2026-12-09` → Instagram + Facebook, recorded in `state/published.json`. Nothing else has been published for real.
- Meta tokens expired on 2026-12-09 (`OAuthException` 190, subcode 463). Regenerate a long-lived Page token, then update local `.env` and the GitHub `BOT_ENV` secret. Not done since.
- Instagram publish permissions (`instagram_content_publish`, `pages_read_engagement`) were never confirmed for the app.
- TikTok: app `7717300120085186567` still pending review; domain verification for `fluencia.it` failed (verification file 404); `TIKTOK_REFRESH_IT` now has a value in `.env` but has never been exercised. Treat TikTok as unproven, not working.
- `PUBLIC_BASE_URL=https://raw.githubusercontent.com/gmphub/botnet/main` — media must be committed to `out/` and pushed before a real publish, otherwise IG/FB fetch 404s.

Accounts: IG `@fluencia.it` (`74094341951`), `@gmp_professorparticular` (`61538461164`); FB pages `1469462242919121`, `263833220683870`; Meta app `FluenciaMarket` `1702658888118724`.

## Known cleanup / next steps

1. Remove the two GitHub links from the dashboard modals and replace them with working in-page actions (edit caption, approve day, add channel).
2. Delete committed debris: `test_slide_trace.jpg`, `out/comparison.jpg`, `out/reference_approved.png`.
3. Decide whether IT posts stay in `content/calendar.json` (filtered) or move to a separate file.
4. Refresh Meta tokens, verify IG permissions, then do one real PT publish end to end from the dashboard path and confirm the post appears.
5. Leave TikTok alone until review + domain verification are resolved.
