# Meta App Review — draft prepared 2026-12-14

App: **FluenciaMarket** (`1702658888118724`), business `1469468072918538`.
Submission draft (not submitted): `submission_id=1708314660886480`, narrowed to a
single permission: **instagram_manage_insights** (shown in the Instagram use
case as `instagram_business_manage_insights`, status "Ready for test").

## Why this permission

Our local dashboard server (`serve.py`, endpoint `GET /api/analytics`) calls
`GET /{ig-media-id}/insights?metric=reach,saved,shares,comments,likes` for the
owner's own Instagram business account. Without advanced access Meta returns
error #10 ("Application does not have permission for this action") — verified
2026-12-14. With it, per-post reach/saves appear next to likes/comments in the
dashboard History page. No other use: no follower profiling, no ads, no
third-party sharing, no messaging.

## Draft answers for the review form

**Permitted use / how the permission is used (step by step):**
1. The app owner (sole user) logs in to Facebook via Facebook Login for Business
   and connects the Fluencia Instagram professional account (`@gmp_professorparticular`
   and `@fluencia.it`) and Facebook Pages he owns.
2. The app publishes the owner's prepared language-course posts (carousels/Reels)
   to those accounts with `instagram_content_publish` / `pages_manage_posts`.
3. After publishing, the app records each post's ID and timestamp locally.
4. In the dashboard **History** page, the app calls the Instagram insights
   endpoint for those own posts only (`reach`, `saved`, `shares`, `comments`,
   `likes`) and displays the numbers next to the post title, with a link to the
   public post. Reach/saves tell the owner which lesson topics help students,
   so he can plan the next posts.

**Data handling:** Platform Data (own-account media IDs, timestamps, insight
metrics) is stored only on the owner's computer (local dashboard) and in the
app's private GitHub repo (`state/media_ids.json`, `state/published.json`).
It is never sold, shared with third parties, or used for ads/profiling.
Access tokens live only in the owner's local `.env` / GitHub Actions secret.
Data is kept while the accounts are active; deleting the local files removes it.

**Reviewer instructions:** Dashboard runs locally (localhost). Reviewer test
flow: open the dashboard → click **History** (top-right) → scroll the published
posts list → each Instagram row shows likes/comments and an "Open post" link;
reach/saves appear on the same line once approved. (Until approval, the API
returns error #10 and the page shows likes/comments from the basic media fields.)

**Screencast shot list (record ~30–45s):**
1. Dashboard Campaigns view (week list) — 3s
2. Click **History** — show totals (Published / Instagram / Facebook / This week) — 5s
3. Scroll rows: dates in Brazil time, platform/format badges, likes/comments, "Open post" — 15s
4. Click an "Open post" link → the Instagram post opens — 5s
5. Back to History, end on the numbers line where reach/saves will appear — 5s

## Remaining blockers before Submit

- [x] `privacy.html` deployed to fluencia.it (200 OK, 2026-12-14); Privacy
      Policy URL and Data Deletion URL set to `https://fluencia.it/privacy.html`.
- [x] App category set to Education (Istruzione) in App Settings → Basic.
- [x] Web platform added (`https://fluencia.it/`) — required before the
      Reviewer Instructions section unlocks.
- [x] Permitted use section saved: description + compliance checkbox +
      screencast uploaded (32s, cut from dashboard screenshots).
- [x] Data handling section saved: processor GitHub, Inc. (cloud/IT services,
      United States); controller Gian Mario Pintus (Fluencia - gmp Academy),
      country Italia; no government requests in last 12 months.
- [x] Reviewer instructions section saved: access instructions text +
      "No" to Facebook Login on the public website. (Optional supporting-docs
      upload skipped — the required screencast is in Permitted use.)
- [ ] **Business verification** (Verifica section): portfolio "Fluencia" is
      linked but **not verified**. Owner-only: complete verification in Meta
      Business Suite → Security Center with business details/documents.
- [ ] Final **Submit for review** click (enabled once verification passes).

Notes: `instagram_manage_insights` was the only permission left in the draft
submission; all auto-suggested extras (ads, messages, comments, events,
Human Agent) were removed.
