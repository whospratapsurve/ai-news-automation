from news_sphere.cli import main


def test_cli_config_check_succeeds_without_credentials(monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("INSTAGRAM_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("INSTAGRAM_ACCOUNT_ID", raising=False)

    assert main(["config-check"]) == 0
    output = capsys.readouterr().err
    assert '"event": "configuration_valid"' in output
    assert "missing" not in output


def test_cli_dry_run_succeeds_without_credentials(monkeypatch, capsys):
    for name in ("GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "INSTAGRAM_ACCESS_TOKEN", "INSTAGRAM_ACCOUNT_ID"):
        monkeypatch.delenv(name, raising=False)

    assert main(["run", "--dry-run"]) == 0
    assert "pipeline_ready" in capsys.readouterr().err


def test_cli_never_logs_configured_credential_values(monkeypatch, capsys):
    secret = "do-not-print-this-secret"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", secret)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "review-chat")

    assert main(["config-check"]) == 0
    output = capsys.readouterr().err
    assert secret not in output
    assert "gemini\": true" in output
