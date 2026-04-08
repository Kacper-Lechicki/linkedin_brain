# linkedin-brain guide

This document explains **what the tool does**, **how to use it from a user perspective**, and **how it works under the hood technically** in a straightforward but detailed way.

For installation, full CLI flags, and legal/security notes, see `README.md`.

---

## 1. What is it for?

**linkedin-brain** is a CLI application that:

1. Scrapes your LinkedIn profile and posts (using your own browser session).
2. Optionally sends posts to an AI model to build a writing voice profile.
3. Writes everything into a single Markdown note in your Obsidian vault.

In one line: **LinkedIn -> scraping -> (optional) AI -> ready note in vault**.

---

## 2. High-level architecture

```
Config + LinkedIn URL
    -> browser cookies (browser-cookie3)
    -> Playwright (headless Chromium)
    -> profile + posts scraping
    -> normalization/deduplication
    -> (optional) PII redaction + AI calls
    -> renderer
    -> <vault>/resources/linkedin_brain.md
```

The codebase keeps strict module boundaries: each file has one primary responsibility.

| Module            | Responsibility                                                          |
| ----------------- | ----------------------------------------------------------------------- |
| `cli.py`          | Thin entrypoint + CLI parsing (`setup` + default run options)           |
| `setup_wizard.py` | Interactive setup and field updates                                     |
| `run_pipeline.py` | Main runtime flow (auto-resume, scrape, optional AI, render)            |
| `reporting.py`    | Sync status reporting                                                   |
| `scraper.py`      | Public scraper API re-exports                                           |
| `scraper_*.py`    | Split scraper internals (cookies, page guards, profile, activity, run)  |
| `selectors.py`    | Central source of LinkedIn selectors                                    |
| `parser.py`       | Data models (`Profile`, `Post`), text cleanup, date parsing             |
| `synthesizer.py`  | AI prompts, PII redaction, voice profile synthesis (Markdown + JSON)    |
| `ai_client.py`    | Provider adapters, retry/backoff, token accounting                      |
| `renderer.py`     | Final Obsidian Markdown output                                          |
| `config.py`       | Config/cache in `~/.linkedin-brain`, validation, permissions, error log |

Entry points:

- `linkedin-brain` -> `linkedin_brain.cli:main` (from `pyproject.toml`)
- `python -m linkedin_brain`

---

## 3. CLI user flow

The user-facing interface is intentionally minimal:

1. **`setup`**: first-run configuration or single-field update.
2. **`linkedin-brain`**: full-history scrape in stable mode with auto-resume.
3. Optional safe runtime tuning flags (`--max-scrolls`, `--no-new-limit`, `--checkpoint-every-scrolls`) when defaults need adjustment.

Detailed run flow for default command:

1. Validate config (provider/model/vault path/LinkedIn URL/API key).
2. Cache housekeeping (`--purge-cache`, `--cache-ttl-days`).
3. Full scrape of profile + own posts with fixed safe limits.
4. Incremental checkpoint writes during scraping (per activity URL).
5. Completion report (per-URL reason, warnings, overall complete/incomplete).
6. Optional AI voice profile generation with confirmation.
7. Rendering into one vault note + final token/cost summary.

---

## 4. Configuration and cache (`config.py`)

- Paths:
  - config: `~/.linkedin-brain/config.json`
  - cache: `~/.linkedin-brain/cache/*.json`
  - checkpoints: `~/.linkedin-brain/checkpoints/*.json`
  - error log: `~/.linkedin-brain/errors.log`
- Permissions:
  - directory: `700` (where supported),
  - files: `600` (best effort, no hard fail on unsupported platforms).
- Supported providers: `openai`, `anthropic`, `gemini`, `openrouter`, `ollama`.
- `validate_config` ensures:
  - provider/model/vault/linkedin URL correctness,
  - API key for non-Ollama providers,
  - valid `ollama_base_url` (http/https + host).
- If config JSON is corrupt:
  - file is moved to `config.json.corrupt.<timestamp>`,
  - app falls back to empty config.

### Post cache and checkpoints

- Each profile uses one cache file `<slug>.json` with:
  - `created_at`
  - `posts` (raw post list)
- TTL behavior:
  - expired entries are ignored,
  - a cleanup pass removes expired cache files.
- Checkpoints are written incrementally during scraping and reused automatically on next run unless `--fresh` is used.

---

## 5. LinkedIn scraping (`scraper.py`)

### 5.1 Authentication

- `browser-cookie3` loads `.linkedin.com` cookies from the selected browser.
- `li_at` cookie is required; without it scraping fails with a clear error.
- Cookies are injected into Playwright browser context.

### 5.2 Browser runtime

- Scraper runs **headless Chromium** via Playwright.
- If Chromium is missing, the app performs one-time install:
  - `python -m playwright install chromium`
- User-agent and viewport are explicitly set for stable behavior.

### 5.3 Profile scraping

- Scrapes `/in/<slug>/`, then performs controlled scrolling to trigger lazy-loaded sections.
- Extracted fields:
  - name, headline, location, about
  - experience, education, skills
- List-section fallback:
  - if lists are empty on main profile page, scraper tries `/details/experience|education|skills`.
- Missing `name` causes a hard failure (`ScrapeError`) because output quality cannot be trusted.

### 5.4 Activity/posts scraping

- Scrapes multiple activity views because a single view is often incomplete:
  - `.../recent-activity/all/`
  - `.../recent-activity/posts/`
  - `.../recent-activity/shares/`
  - `.../recent-activity/`
- Per URL loop includes:
  - iterative scrolling,
  - attempts to click "Show more"/"Pokaż więcej",
  - DOM-progress wait (short probe loop after scroll),
  - DOM and scroll-height stagnation heuristics,
  - controlled page reload on stalls.
- Stop conditions (stable profile):
  - fixed max scroll budget,
  - `no_new_streak` with stagnation.
- Results are merged and deduplicated by:
  - `urn` when present,
  - fallback key `date + content`.
- Scraper processes all activity views and writes resumable checkpoint progress.

### 5.5 Resume and completeness

- If run is interrupted or ends as incomplete, next `linkedin-brain` execution resumes automatically.
- `--fresh` clears checkpoint and forces full restart.
- Completion status is based on per-URL exit reasons and printed as an explicit run report.

---

## 6. Selectors and DOM resilience (`selectors.py`)

- Selectors are centralized in one file instead of being scattered.
- For new profile UI, selectors prefer semantic anchors (`componentkey`, `data-testid`) over hashed classes.
- Activity feed selectors keep compatibility with the Ember-based feed layout.
- When LinkedIn HTML changes, updates are usually localized to this file.

---

## 7. Data model and parsing (`parser.py`)

- `Post`: `content`, `date`, `urn`, `reactions`, `comments`, `source`.
- `Profile`: `name`, `headline`, `location`, `about`, `slug`, `experience`, `education`, `skills`.
- `clean_html`: strips tags and normalizes whitespace.
- `parse_reactions_text`: extracts numeric counts from strings like `"1,234"` / `"42 reactions"`.
- `parse_linkedin_relative_date`:
  - supports PL and EN relative formats (e.g. `2 h`, `3 miesiące temu`, `yesterday`),
  - includes best-effort parsing for selected absolute formats.

This is important for rendering because posts are sorted chronologically when possible.

---

## 8. AI layer (`synthesizer.py` + `ai_client.py`)

### 8.1 AI outputs

Two outputs are generated:

1. **Voice profile in Markdown** (human-readable sections).
2. **Voice insights in JSON** (structured machine-readable profile).

A single total token usage value is tracked across calls.

### 8.2 PII redaction (default ON)

Before AI calls, post content is sanitized:

- emails -> `[REDACTED_EMAIL]`
- phone numbers -> `[REDACTED_PHONE]`
- URLs:
  - tracking params (`utm_*`, `fbclid`, `gclid`) removed,
  - plain `www.*` patterns may be masked.

Redaction stays enabled in normal flow.

### 8.3 Provider adapters

Supported providers:

- OpenAI
- Anthropic
- Gemini
- OpenRouter (OpenAI-compatible API)
- Ollama (local HTTP, no extra SDK)

`build_shared_client` creates one shared client per run (except Ollama), reducing overhead.

### 8.4 Retry and reliability

- Up to `MAX_RETRIES = 4` with exponential backoff (`2^attempt` seconds).
- Retry covers:
  - HTTP `429/5xx`,
  - network and timeout classes,
  - common provider SDK transient errors.
- After retries are exhausted, an `AIError` is raised.

### 8.5 Cost estimation

- `estimate_cost` uses fixed rates from `COST_PER_M_TOKENS`.
- Values are rough operational estimates, not exact billing statements.

---

## 9. Obsidian rendering (`renderer.py`)

- Output path: `<vault>/resources/linkedin_brain.md`
- Note structure:
  - YAML front matter (`updated`, `linkedin`)
  - `## Identity`
  - `## Voice profile` (optionally includes JSON insights block)
  - `## Posts`
- AI voice Markdown is normalized:
  - model-added top title is removed if present,
  - headings are shifted to fit under renderer-owned sections.
- Posts are rendered newest -> oldest when dates are parseable, with metadata:
  - date
  - reactions
  - comments
- Unparseable dates do not fail the run; those posts use deterministic fallback ordering.

---

## 10. Security and privacy (practical view)

- Config and cache are local in the user home directory with restrictive permissions.
- API keys are not intended to be written to logs.
- Default PII redaction reduces sensitive data leakage to cloud models.
- Cloud providers require explicit user confirmation before AI upload.
- Ollama traffic can stay local (`localhost`) unless user explicitly points to another host.

---

## 11. Limitations and intentional trade-offs

- Scraping depends on LinkedIn HTML and may require selector updates after UI changes.
- An active LinkedIn browser session (`li_at` cookie) is required.
- AI output quality and cost depend on selected model/provider.
- Cache is intentionally simple (per-profile slug) to keep behavior predictable.
- Output is intentionally a single note file for operational simplicity.

---

## 12. Warning model and user-visible signals

The runtime separates two classes of runtime events:

- **Warnings** - recoverable parse/click/reload issues that can affect coverage quality.
- **Internal recoveries** - low-level transient recoveries while the run continues (informational).

Normal UX goal:

- avoid noisy low-level scraper logs in terminal output,
- keep final report clear: status, counts, warnings, internal recoveries.

Hard stop signal remains unchanged:

- `Scrape error: ...` means run stopped and needs action (most often session/login refresh).

---

## 13. Performance regression check (manual)

For release checks, measure wall-clock runtime and output quality with:

```bash
/usr/bin/time -p uv run linkedin-brain --fresh
```

Capture:

- elapsed `real` time,
- `Posts collected`,
- `History sync status`.

Compare to previous baseline before shipping.

---

## 14. Where to debug or extend

| Topic                           | File / symbols                                   |
| ------------------------------- | ------------------------------------------------ |
| CLI flags and run flow          | `cli.py`, `run_pipeline.py`                      |
| Config and cache validation     | `config.py`                                      |
| LinkedIn selectors              | `selectors.py`                                   |
| Scroll/DOM-progress heuristics  | `scraper_activity.py` (`_scrape_posts_from_url`) |
| Post merging and deduplication  | `scraper_activity.py` (`_merge_unique_posts`)    |
| Prompts and PII redaction       | `synthesizer.py`                                 |
| Retry/backoff/provider adapters | `ai_client.py`                                   |
| Final Markdown output shape     | `renderer.py`                                    |

Together with `README.md`, this should be enough to understand the complete pipeline: **from LinkedIn URL to final vault note**.
