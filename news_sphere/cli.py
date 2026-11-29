"""Command-line interface for News Sphere 24/7."""

from __future__ import annotations

import argparse
import json
import logging

from news_sphere.config import load_settings
from news_sphere.content.pipeline import generate_eligible_content
from news_sphere.design.history import DesignHistoryStore
from news_sphere.logging_config import configure_logging
from news_sphere.pipeline import run_pipeline
from news_sphere.rss.pipeline import collect_and_analyze


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="news-sphere", description="News Sphere 24/7 automation foundation")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check = subparsers.add_parser("config-check", help="Validate settings and report configured integrations")
    check.set_defaults(handler=_config_check)

    run = subparsers.add_parser("run", help="Run the pipeline startup path")
    run.add_argument("--dry-run", action="store_true", help="Do not contact external services")
    run.set_defaults(handler=_run)

    collect = subparsers.add_parser("collect", help="Collect RSS stories, verify, rank, and save them locally")
    collect.add_argument("--database", help="SQLite database path (defaults to NEWS_SPHERE_DATABASE_PATH)")
    collect.add_argument("--max-age-hours", type=int, help="Maximum story age (defaults to NEWS_SPHERE_MAX_AGE_HOURS)")
    collect.add_argument("--limit", type=int, default=20, help="Maximum new story details in output (default: 20)")
    collect.set_defaults(handler=_collect)

    generate = subparsers.add_parser("generate", help="Draft verified RSS stories and render branded graphics")
    generate.add_argument("--database", help="RSS SQLite path (defaults to NEWS_SPHERE_DATABASE_PATH)")
    generate.add_argument("--history-db", help="Design history SQLite path (defaults to NEWS_SPHERE_DESIGN_HISTORY_PATH)")
    generate.add_argument("--output-dir", help="Output directory (defaults to NEWS_SPHERE_OUTPUT_DIR)")
    generate.add_argument("--max-stories", type=int, default=5, help="Maximum eligible stories to generate (default: 5)")
    generate.add_argument("--force", action="store_true", help="Regenerate stories already recorded in design history")
    generate.set_defaults(handler=_generate)

    feedback = subparsers.add_parser("design-feedback", help="Record a design rating for future layout variety")
    feedback.add_argument("story_id", help="Story ID shown by the generate command")
    feedback.add_argument("--variant", choices=("single", "carousel"), required=True)
    feedback.add_argument("--rating", type=int, choices=range(1, 6), required=True, help="Rating from 1 to 5")
    feedback.add_argument("--note", default="", help="Optional feedback note (up to 500 characters)")
    feedback.set_defaults(handler=_design_feedback)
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


def _collect(settings, args: argparse.Namespace) -> int:
    if args.limit < 1 or args.limit > 200:
        print("Configuration error: --limit must be between 1 and 200")
        return 2
    max_age_hours = args.max_age_hours if args.max_age_hours is not None else settings.max_age_hours
    if not 1 <= max_age_hours <= 336:
        print("Configuration error: --max-age-hours must be between 1 and 336")
        return 2
    database_path = args.database or settings.database_path
    try:
        summary = collect_and_analyze(database_path=database_path, max_age_hours=max_age_hours)
    except Exception as exc:
        # Do not emit request exception details: they can contain full URLs.
        logging.getLogger(__name__).error(
            "RSS collection could not be completed",
            extra={"event": "rss_collection_failed", "fields": {"error_type": type(exc).__name__}},
        )
        return 1
    logging.getLogger(__name__).info(
        "RSS collection and analysis finished",
        extra={
            "event": "rss_collection_complete",
            "fields": {"fetched_articles": summary.fetched_articles, "counts": summary.counts},
        },
    )
    print(json.dumps(summary.to_dict(limit=args.limit), ensure_ascii=False, indent=2))
    if summary.attempted_sources and len(summary.failed_sources) == summary.attempted_sources:
        return 1
    return 0


def _generate(settings, args: argparse.Namespace) -> int:
    try:
        summary = generate_eligible_content(
            rss_database_path=args.database or settings.database_path,
            history_database_path=args.history_db or settings.design_history_path,
            output_dir=args.output_dir or settings.output_dir,
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            max_stories=args.max_stories,
            force=args.force,
        )
    except ValueError as exc:
        print(f"Configuration error: {exc}")
        return 2
    except Exception as exc:
        logging.getLogger(__name__).error(
            "Content generation could not be completed",
            extra={"event": "content_generation_failed", "fields": {"error_type": type(exc).__name__}},
        )
        return 1
    logging.getLogger(__name__).info(
        "Content generation finished",
        extra={
            "event": "content_generation_complete",
            "fields": {"generated": len(summary.generated), "failed": len(summary.failed)},
        },
    )
    print(json.dumps(summary.to_dict(), ensure_ascii=False, indent=2))
    return 1 if summary.failed else 0


def _design_feedback(settings, args: argparse.Namespace) -> int:
    try:
        with DesignHistoryStore(settings.design_history_path) as history:
            history.record_feedback(story_id=args.story_id, variant=args.variant, rating=args.rating, note=args.note)
    except LookupError:
        print("No saved design matches that story and variant")
        return 2
    logging.getLogger(__name__).info(
        "Design feedback recorded",
        extra={"event": "design_feedback_recorded", "fields": {"variant": args.variant, "rating": args.rating}},
    )
    return 0
