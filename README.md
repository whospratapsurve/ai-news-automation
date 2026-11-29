# News Sphere 24/7

Python foundation for an Instagram news automation system. Phases 1–3 provide secure environment-based settings, structured logging, a CLI, RSS collection and screening, Gemini copy generation, Pillow editorial graphics, and local SQLite history. Telegram and Instagram publishing and scheduled production runs are not implemented yet.

## Requirements

- Windows 10/11
- Python 3.11 or newer
- PowerShell

## Windows setup

From the repository folder, create and activate a virtual environment:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Copy `.env.example` to `.env` if you want to override local settings. The example contains no credentials. Keep a real Gemini credential in your local ignored `.env` or deployment secret store; never commit it. RSS collection and tests do not need API keys; the `generate` command requires `GEMINI_API_KEY`.

Run the CLI from the repository root:

```powershell
python -m news_sphere --help
python -m news_sphere config-check
python -m news_sphere run --dry-run
```

Collect and analyze RSS feeds:

```powershell
python -m news_sphere collect
python -m news_sphere collect --max-age-hours 24 --database data/news.sqlite3 --limit 10
```

`collect` fetches enabled feeds, filters undated, future-dated, and stale articles, groups likely duplicate stories, assesses cross-publisher coverage, ranks candidates, and writes article/source details and run assessments to SQLite. The default database is `data/news_sphere.sqlite3` and is ignored by Git. The default freshness window is 36 hours. Use `NEWS_SPHERE_DATABASE_PATH` and `NEWS_SPHERE_MAX_AGE_HOURS` to change those defaults.

The equivalent installed CLI is available after `pip install -e .`:

```powershell
pip install -e .
news-sphere config-check
news-sphere collect
```

## Phase 3: Gemini copy and editorial graphics

Generate content only for stories stored as eligible and corroborated by Phase 2:

```powershell
python -m news_sphere generate --max-stories 5
python -m news_sphere generate --force --max-stories 2
```

The default model is `gemini-3.1-flash-lite`; `GEMINI_MODEL` can change it. The model is called with structured JSON output. Its input is limited to the verified story's RSS title, excerpt, publication date, publisher, and URL. Each output claim must include a quote and URL from that material. Local validation checks the quote against stored RSS text, checks key-term overlap and numeric facts, requires claim references for every copy block, and requires exactly five ordered carousel slides. Stories that fail validation are not rendered or marked generated. These checks reduce unsupported copy; they cannot prove semantic truth, so review the generated draft and source links before any future publishing step.

The Pillow engine writes a branded 1080×1350 single-image post and five 1080×1350 carousel slides to `outputs/news/<story_id>/`. It draws the News Sphere orbital wordmark in code, applies publisher credits, and selects among editorial palettes, layouts, and serif/sans typography. Design profile usage is tracked in `data/design_history.sqlite3`; use that history to avoid recent repetitions. Rate a design for future selection:

```powershell
python -m news_sphere design-feedback <story_id> --variant single --rating 5 --note "Strong hierarchy"
```

Generated copy and design choices are saved to `outputs/news/<story_id>/content.json`. The database stores completed story IDs, model names, source hashes, design profile IDs, output paths, and optional ratings. Use `--force` to regenerate a story already recorded in design history.

The default Gemini model is listed by Google as a cost-efficient Flash-Lite option with free-tier access, subject to current availability and rate limits. See [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing/). Model access and pricing can change; the model name is configurable. The CLI and tests do not print credential values.

## Configured feeds

The enabled feed list lives in [`news_sphere/rss/sources.py`](news_sphere/rss/sources.py). It includes:

| Publisher | Coverage | Source role |
| --- | --- | --- |
| [Press Information Bureau (India)](https://pib.gov.in/ViewRss.aspx?lang=1&reg=17) | English press releases | Primary government source |
| [Reserve Bank of India](https://www.rbi.org.in/Scripts/rss.aspx) | Press releases | Primary central-bank source |
| [The Indian Express](https://indianexpress.com/rss/) | India and world sections | Editorial reporting; both feeds count as one publisher |
| [BBC News](https://operations.bbc.co.uk/platform/feeds/NewsHeadlinesWorldEdition.htm) | World | International editorial reporting |
| [The Guardian](https://www.theguardian.com/help/feeds) | World | International editorial reporting |

Feeds are fetched over HTTPS with a timeout and a 3 MB response limit. Article links are restricted to the expected publisher domains, tracking parameters are removed, and each article retains its canonical URL, publisher ID/name, feed and publisher URLs, source role, publication date, categories, and ranking weight. Feed failures are reported individually so one unavailable publisher does not stop the other feeds.

RSS terms differ by publisher. The Indian Express and Guardian describe their feeds as for personal, non-commercial use. Confirm permissions before using their material in commercial publishing or reproducing feed text. This system stores RSS titles and short feed summaries for analysis; it does not fetch or republish full articles. Primary government sources are authoritative for what an agency said or did, but do not independently validate the agency's claims.

## Verification and ranking

- Exact canonical URLs are deduplicated. Likely story duplicates are clustered by conservative headline token overlap; each publisher is counted once even if it has multiple feeds.
- The default window is 36 hours. Missing dates, dates more than two hours in the future, and older items are rejected from analysis.
- A story is marked `corroborated` only when similar coverage is found from at least two distinct publisher IDs. A single-publisher story is `unsupported`; explicit unconfirmed language is held; and differences in explicit negation or a small set of opposite action verbs are flagged as a `conflict_candidate`. Only `corroborated` stories have `eligible=true`.
- Stories are ranked using recency, a configurable publisher weight, number of distinct publishers, and public-interest topic terms. Publisher weights are editorial ranking inputs, not probabilities of truth.

This is a screening gate, not a semantic fact-checker. Matching coverage does not prove every claim is true, and lexical conflict checks cannot detect every contradiction. Important or sensitive claims still need a human to inspect the linked reports and primary evidence before they are used. Unsupported and conflict-flagged items are retained in the run assessment for review, but are not marked eligible.

## Storage and GitHub Actions

SQLite article metadata is kept locally for up to 30 days to support cross-run deduplication and corroboration. Collection runs and their source assessments are also stored in the database. A local database persists across invocations. GitHub-hosted runners are temporary, so a scheduled workflow will need an external or artifact-backed persistence plan before it can use prior-run evidence; the current Actions workflow runs CI tests only.

The CI workflow installs `requirements.txt` and runs the test suite on GitHub-hosted Ubuntu. `python -m news_sphere collect` works on Windows and Linux. Do not print environment variables or enable shell tracing around secrets in future workflows.

## Tests

```powershell
python -m pytest
```

## Project layout

```text
news_sphere/
  config.py              Environment settings and validation
  logging_config.py      JSON structured logging
  pipeline.py            Phase 1 startup path
  interfaces/            Shared models and future integration contracts
  rss/                   Sources, collection, normalization, analysis, SQLite
  content/               Gemini client, grounded schema, validation, pipeline
  design/                Pillow renderer, palettes, history, feedback
tests/                   Unit and pipeline tests
requirements.txt         Runtime and test dependencies
pyproject.toml           Package metadata and console entry point
```

## Planned phases

1. Foundation: package, configuration, logging, CLI, and tests.
2. RSS intake, source metadata, freshness, story deduplication, and corroboration screening.
3. Gemini drafting, grounded copy checks, editorial image/carousel generation, and design feedback history.
4. Telegram preview and approval/rejection flow.
5. Instagram publishing after manual approval, scheduling, durable production storage, and operations.

Instagram publishing is intentionally not implemented. No Cloudflare Worker files are part of this RSS phase.
