## Summary
- What changed (calendar/copy, render assets, code, workflow)?

## Affected
- [ ] `content/calendar.json` (dates/langs):
- [ ] `render.py` / `out/` regenerated? (`python render.py --force` if needed)
- [ ] Workflow/secrets/docs only

## Posting checklist (if touching publishing)
- [ ] Posts approved where needed (`python publish.py approve YYYY-MM`)
- [ ] Local dry run done: `python publish.py run --lang ... --date ... --dry-run`
- [ ] `PUBLIC_BASE_URL` / `BOT_ENV` considerations noted (no secrets committed)

## Notes for collaborators/agents
- State updates (`state/published.json`) are normally committed by CI/bot runs; avoid manual conflicts.
