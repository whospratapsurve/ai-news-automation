"""Environment-based configuration with credential-safe representations."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv


@dataclass(frozen=True, repr=False)
class Settings:
    log_level: str = "INFO"
    timezone: str = "Asia/Kolkata"
    max_age_hours: int = 36
    database_path: str = "data/news_sphere.sqlite3"
    gemini_model: str = "gemini-3.1-flash-lite"
    design_history_path: str = "data/design_history.sqlite3"
    output_dir: str = "outputs/news"
    gemini_api_key: str | None = field(default=None, repr=False)
    telegram_bot_token: str | None = field(default=None, repr=False)
    telegram_chat_id: str | None = field(default=None, repr=False)
    instagram_access_token: str | None = field(default=None, repr=False)
    instagram_account_id: str | None = field(default=None, repr=False)

    def __repr__(self) -> str:
        return (
            "Settings(log_level={!r}, timezone={!r}, integrations={})".format(
                self.log_level,
                self.timezone,
                ", ".join(f"{name}={'configured' if value else 'missing'}" for name, value in self.integration_status().items()),
            )
        )

    def integration_status(self) -> dict[str, bool]:
        """Return presence flags only; never return credential values."""
        return {
            "gemini": bool(self.gemini_api_key),
            "telegram": bool(self.telegram_bot_token and self.telegram_chat_id),
            "instagram": bool(self.instagram_access_token and self.instagram_account_id),
        }

    def validate(self) -> None:
        """Validate non-secret settings without requiring optional integrations."""
        allowed_levels = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if self.log_level.upper() not in allowed_levels:
            raise ValueError("NEWS_SPHERE_LOG_LEVEL must be a standard logging level")
        if not 1 <= self.max_age_hours <= 336:
            raise ValueError("NEWS_SPHERE_MAX_AGE_HOURS must be between 1 and 336")
        if not self.database_path.strip():
            raise ValueError("NEWS_SPHERE_DATABASE_PATH must not be empty")
        if not self.gemini_model.strip():
            raise ValueError("GEMINI_MODEL must not be empty")
        if not self.design_history_path.strip():
            raise ValueError("NEWS_SPHERE_DESIGN_HISTORY_PATH must not be empty")
        if not self.output_dir.strip():
            raise ValueError("NEWS_SPHERE_OUTPUT_DIR must not be empty")
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("NEWS_SPHERE_TIMEZONE must be a valid IANA timezone") from exc


def load_settings(*, load_dotenv_file: bool = True) -> Settings:
    """Load configuration from process environment, optionally reading local .env."""
    if load_dotenv_file:
        load_dotenv(override=False)
    settings = Settings(
        log_level=os.getenv("NEWS_SPHERE_LOG_LEVEL", "INFO").strip().upper(),
        timezone=os.getenv("NEWS_SPHERE_TIMEZONE", "Asia/Kolkata").strip(),
        max_age_hours=_int_env("NEWS_SPHERE_MAX_AGE_HOURS", 36),
        database_path=os.getenv("NEWS_SPHERE_DATABASE_PATH", "data/news_sphere.sqlite3").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip(),
        design_history_path=os.getenv("NEWS_SPHERE_DESIGN_HISTORY_PATH", "data/design_history.sqlite3").strip(),
        output_dir=os.getenv("NEWS_SPHERE_OUTPUT_DIR", "outputs/news").strip(),
        gemini_api_key=_optional_env("GEMINI_API_KEY"),
        telegram_bot_token=_optional_env("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_optional_env("TELEGRAM_CHAT_ID"),
        instagram_access_token=_optional_env("INSTAGRAM_ACCESS_TOKEN"),
        instagram_account_id=_optional_env("INSTAGRAM_ACCOUNT_ID"),
    )
    settings.validate()
    return settings


def _optional_env(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
