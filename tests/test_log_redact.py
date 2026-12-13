"""The log never shows the Telegram bot token or API keys from request URLs."""
import io
import logging

from backend import log_redact


def test_bot_token_and_query_keys_are_hidden():
    stream = io.StringIO()
    handler = log_redact.install(logging.StreamHandler(stream))
    log = logging.getLogger("test_log_redact")
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        log.info('HTTP Request: POST %s "HTTP/1.1 200 OK"', "https://api.telegram.org/bot123456:AAbc-DEF_ghi/getMe")
        log.info("GET https://example.com/v1/models?key=SECRETVALUE123&alt=json")
        log.info("Authorization: Bearer abcdefghijklmnopqrstuvwxyz")
    finally:
        log.removeHandler(handler)
    out = stream.getvalue()
    assert "AAbc-DEF_ghi" not in out and "/bot<redacted>/getMe" in out
    assert "SECRETVALUE123" not in out and "key=<redacted>&alt=json" in out
    assert "abcdefghijklmnop" not in out


def test_plain_messages_are_untouched():
    assert log_redact.redact("Rendered beat 3 of 8") == "Rendered beat 3 of 8"


def test_tracebacks_are_hidden_too():
    stream = io.StringIO()
    handler = log_redact.install(logging.StreamHandler(stream))
    log = logging.getLogger("test_log_redact_tb")
    log.addHandler(handler)
    try:
        try:
            raise RuntimeError("Client error for url 'https://api.telegram.org/bot123456:AAbc-DEF_ghi/getMe'")
        except RuntimeError:
            log.error("Polling failed", exc_info=True)
    finally:
        log.removeHandler(handler)
    out = stream.getvalue()
    assert "Polling failed" in out and "RuntimeError" in out
    assert "AAbc-DEF_ghi" not in out
