# snuphya

Automated announcement checker for the SNU Physics & Astronomy intranet.

Periodically scrapes announcements, summarizes them via Claude, and sends notifications through email, LINE, and Todoist.

## Structure

```
main.py            Main loop and orchestration
config.py          Paths, constants, Claude client
cookie_manager.py  Cookie-based session login and persistence
db.py              SQLite (checked items, click counts, batch list)
healthcheck.py     Healthcheck pings and the login heartbeat
login_failure.py   Login failure streak for healthcheck alerting
scraper.py         HTTP scraping, file/image download, JSON I/O
batch.py           Claude Message Batches API lifecycle
notifier.py        Email, LINE, Todoist, urgency analysis
models.py          Pydantic model (AnnouncementCheck)
```

## Workflow

1. **Scrape** - Fetches graduate/undergraduate announcements from the intranet
2. **Urgency check** - Uses Claude to flag TA/proctor recruitment (most important: email, LINE, Todoist due in 5 min) and scholarships (next: email, Todoist due today); these are summarized right away instead of in the batch
3. **Batch summarize** - Submits announcements to the Claude Message Batches API for summarization
4. **Process results** - Sends summary emails and creates Todoist tasks

## External Dependencies

- `snulogin.py` - SNU intranet login with 2FA (used by cookie_manager for initial login)
- `true_email/` - Email sending (git submodule)
- `true_line/` - LINE messaging (git submodule)

## Environment Variables

| Variable | Purpose |
|----------|---------|
| `ANTHROPIC_API_KEY_SNUPHYA` | Claude API key |
| `CHROMIUM_PATH` | Path to Chromium binary |
| `CHROME_DRIVER_PATH` | Path to ChromeDriver |
| `TODOIST_API_TOKEN` | Todoist API token |
| `HEALTHCHECK_SNUPHYA` | Healthcheck webhook URL |
