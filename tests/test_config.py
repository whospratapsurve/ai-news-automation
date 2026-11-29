from news_sphere.config import Settings, load_settings


def test_settings_defaults_are_safe_and_timezone_is_valid(monkeypatch):
    for name in (
        "GEMINI_API_KEY",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "INSTAGRAM_ACCESS_TOKEN",
        "INSTAGRAM_ACCOUNT_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = load_settings(load_dotenv_file=False)
    assert settings.log_level == "INFO"
    assert settings.timezone == "Asia/Kolkata"
    assert settings.integration_status() == {"gemini": False, "telegram": False, "instagram": False}


def test_settings_repr_never_contains_credentials():
    secret = "credential-that-must-not-appear"
    settings = Settings(gemini_api_key=secret, telegram_bot_token=secret)
    assert secret not in repr(settings)
    assert "gemini=configured" in repr(settings)


def test_invalid_log_level_is_rejected():
    settings = Settings(log_level="TRACE")
    try:
        settings.validate()
    except ValueError as exc:
        assert "NEWS_SPHERE_LOG_LEVEL" in str(exc)
    else:
        raise AssertionError("invalid log level should fail validation")
