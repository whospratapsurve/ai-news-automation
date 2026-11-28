import json
import logging

from news_sphere.logging_config import JsonFormatter


def test_json_formatter_emits_standard_and_structured_fields():
    record = logging.LogRecord("unit.test", logging.INFO, "test.py", 10, "hello", (), None)
    record.event = "test_event"
    record.fields = {"count": 2}

    payload = json.loads(JsonFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "unit.test"
    assert payload["message"] == "hello"
    assert payload["event"] == "test_event"
    assert payload["fields"] == {"count": 2}
