"""Command-line interface for News Sphere 24/7."""

from __future__ import annotations

import argparse
import logging

from news_sphere.config import load_settings
from news_sphere.logging_config import configure_logging
from news_sphere.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="news-sphere", description="News Sphere 24/7 automation foundation")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check = subparsers.add_parser("config-check", help="Validate settings and report configured integrations")
    check.set_defaults(handler=_config_check)

    run = subparsers.add_parser("run", help="Run the pipeline startup path")
    run.add_argument("--dry-run", action="store_true", help="Do not contact external services")
    run.set_defaults(handler=_run)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
    except ValueError as exc:
        print(f"Configuration error: {exc}")
        return 2
    configure_logging(settings.log_level)
    return args.handler(settings, args)


def _config_check(settings, _args: argparse.Namespace) -> int:
    logging.getLogger(__name__).info(
        "Configuration valid",
        extra={
            "event": "configuration_valid",
            "fields": {"timezone": settings.timezone, "integrations": settings.integration_status()},
        },
    )
    return 0


def _run(settings, args: argparse.Namespace) -> int:
    return run_pipeline(settings, dry_run=args.dry_run)
