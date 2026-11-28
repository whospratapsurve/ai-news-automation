# News Sphere 24/7

Python foundation for an Instagram news automation system. Phase 1 provides secure environment-based settings, structured logging, a CLI, and modular service interfaces. It does not yet collect RSS stories, call Gemini, send Telegram messages, render graphics, or publish to Instagram.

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

Copy `.env.example` to `.env` if you want to configure settings locally. The example contains variable names and safe defaults only. Keep real credentials in your local `.env` or your deployment secret store; never commit them. Phase 1 does not need API credentials.

Run the CLI from the repository root:

```powershell
python -m news_sphere --help
python -m news_sphere config-check
python -m news_sphere run --dry-run
```

The equivalent installed command is available after `pip install -e .`:

```powershell
pip install -e .
news-sphere config-check
news-sphere run --dry-run
```

`config-check` reports which integrations have settings present, never their values. `run --dry-run` validates startup and reports that the Phase 1 pipeline is ready; it does not contact external services.

## Tests

```powershell
python -m pytest
```

## Project layout

```text
news_sphere/             Application package and CLI
  config.py              Environment settings and validation
  logging_config.py      JSON structured logging
  pipeline.py            Phase 1 orchestration entry point
  interfaces/            Typed boundaries for future service adapters
tests/                   Automated unit tests
requirements.txt         Runtime and test dependencies
pyproject.toml           Package metadata and console entry point
```

## GitHub Actions

The package can run on `ubuntu-latest` or Windows runners. Install dependencies with `python -m pip install -r requirements.txt`, then invoke `python -m news_sphere run --dry-run`. Add credentials later as GitHub Actions repository or environment secrets; pass them to the process through the workflow's `env` mapping. Do not print secret variables or enable shell tracing around them. Scheduling and external integrations are planned for later phases.

## Planned phases

1. Foundation: package, configuration, logging, CLI, and tests.
2. RSS intake and source verification.
3. Gemini drafting and image/carousel generation.
4. Telegram preview and approval/rejection flow.
5. Instagram publishing after manual approval, plus scheduling and operations.

Instagram publishing is intentionally not implemented in this phase. Existing Cloudflare Worker files, if present, are outside this project foundation and should remain independently managed.
