# Fluencia social bot
One approved post per day per language: Instagram + Facebook automatically, TikTok as a draft you publish in the app.

## Monthly routine
1. I write `content/calendar.json` for the month (Portuguese + Italian). Check the text, especially the Italian.
2. `pip install -r requirements.txt`, then `python render.py` builds `out/<id>/` (needs ffmpeg for the Reels).
3. Look through `out/`, then `python publish.py approve 2026-12`.
4. Commit and push (`content/`, `out/`). The GitHub Action posts each day at 09:00 local time.

## One-time setup
- **Public media URL**: Instagram and Facebook download media from a public address. Easiest: a public GitHub repo and
  `PUBLIC_BASE_URL=https://raw.githubusercontent.com/<user>/<repo>/main`.
- **Meta**: Instagram professional accounts linked to Facebook Pages. One Meta app in Development Mode (you have a role on it).
  Get a long-lived Page token with `pages_manage_posts`, `instagram_basic`, `instagram_content_publish`; the Page token also works
  for the linked Instagram account (use it for both `IG_TOKEN_*` and `FB_PAGE_TOKEN_*`).
- **TikTok**: app with the Content Posting API, scope `video.upload`. Unaudited apps cannot post publicly, so the bot uploads a draft.
- Copy `.env.example` to `.env` (local) or paste its content as the repository secret `BOT_ENV` (GitHub).

## Test first
`python publish.py run --lang it --date 2026-12-04 --dry-run` (set `PUBLIC_BASE_URL` in `.env`), then one real test post.
The real APIs were not called while writing this, so expect to adjust field names on the first run.
Label AI-generated content where the platforms require it.
