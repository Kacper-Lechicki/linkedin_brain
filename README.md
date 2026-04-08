# linkedin-brain

CLI tool that builds an Obsidian knowledge base from your own LinkedIn profile using AI.

## What it does

1. Scrapes **your own** LinkedIn profile and posts using your browser session
2. (Optional) AI generates a voice profile (writing style analysis)
3. Generates a single Obsidian note with identity, voice profile, and posts

## Install

```bash
# All AI providers
pipx install ".[all]"

# Single provider
pipx install ".[openai]"
pipx install ".[anthropic]"
pipx install ".[gemini]"

# Ollama only (no API key needed)
pipx install .
```

Chromium is downloaded automatically on first run (~150MB, one-time).

## Usage

```bash
# Configure once (or update one field)
linkedin-brain setup
linkedin-brain setup --field model

# Default run (full sync; auto-resumes when checkpoint exists)
linkedin-brain

# Start from scratch (ignore checkpoint)
linkedin-brain --fresh

# Optional cache maintenance
linkedin-brain --purge-cache
linkedin-brain --cache-ttl-days 14

# Optional safe tuning (defaults are recommended)
linkedin-brain --max-scrolls 120
linkedin-brain --no-new-limit 12
linkedin-brain --checkpoint-every-scrolls 8
```

## Output

```
<vault>/resources/
└── linkedin_brain.md    # Identity, voice profile, posts
```

## AI Providers

| Provider   | Model            | Est. cost/run |
| ---------- | ---------------- | ------------- |
| OpenAI     | gpt-4o-mini      | ~$0.05        |
| Anthropic  | claude-3-5-haiku | ~$0.07        |
| Gemini     | gemini-2.0-flash | ~$0.02        |
| OpenRouter | any              | variable      |
| Ollama     | llama3.2         | $0.00         |

## Security

- Config stored at `~/.linkedin-brain/config.json` with `chmod 600`
- Post cache stored at `~/.linkedin-brain/cache/*.json` with `chmod 600`
- Resume checkpoints stored at `~/.linkedin-brain/checkpoints/*.json` with `chmod 600`
- API keys never logged
- Playwright runs headless — no session data saved after completion
- Data sent only to the AI provider you select
- PII redaction is always enabled before AI calls in normal flow
- Cloud providers require explicit confirmation before data is sent
- Ollama: zero data leaves your computer

## Privacy and Retention

- Cache entries have TTL (`--cache-ttl-days`, default 30 days)
- Expired cache files are cleaned automatically at run start
- You can force-delete all cache with `--purge-cache`
- PII redaction removes emails and phone numbers; URL tracking params (`utm_*`, `fbclid`, `gclid`) are stripped

## Operational Model

- Minimal public surface: only `setup` and `linkedin-brain`
- One stable runtime profile (balanced pacing, jitter, backoff)
- Default run auto-resumes when a checkpoint exists (`--fresh` starts from zero)
- Safe tuning flags are available but optional; defaults are recommended for normal operation
- Console output stays user-facing: low-level retry/recovery details are tracked internally and
  summarized in the final sync report instead of being streamed as raw scraper warnings

## Reliability Signals

- `Scrape error: ...` means the run stopped and needs user action (usually session/login issue)
- `Warnings` in final report are real recoverable parse/click issues
- `Internal recoveries` in final report are automatic runtime recoveries; informational only
- Full history is best effort: LinkedIn can cap old activity exposure in UI even when scraper limits are increased

## Performance Regression Check

Use this before release to compare wall-clock runtime against your baseline:

```bash
/usr/bin/time -p uv run linkedin-brain --fresh
```

Track at least:

- total run time
- posts collected
- `History sync status` (`complete`/`incomplete`)

## Legal Disclaimer

**This tool is for personal use only.** It scrapes your own LinkedIn profile using your own authenticated browser session.

Using automated tools to access LinkedIn may violate LinkedIn's Terms of Service. By using this tool, you acknowledge that:

- You are scraping **only your own data**
- You accept all responsibility for your use of this tool
- The authors are not liable for any consequences of using this tool
- This tool is not affiliated with or endorsed by LinkedIn

Use at your own risk. Rate limiting is built in to minimize detection.
