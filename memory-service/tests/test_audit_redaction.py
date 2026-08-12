"""Audit-log query redaction: the ?token= header-less auth fallback must never
persist a secret into audit_log (which /admin/audit serves straight back)."""

from urllib.parse import parse_qsl

from app.main import _redact_query


def test_token_value_is_redacted():
    out = _redact_query("token=super-secret-root-token")
    assert out is not None
    assert "super-secret-root-token" not in out
    assert dict(parse_qsl(out))["token"] == "REDACTED"


def test_other_secret_keys_redacted():
    out = _redact_query("key=abc&api_key=def&apikey=ghi&password=jkl")
    assert out is not None
    for leaked in ("abc", "def", "ghi", "jkl"):
        assert leaked not in out


def test_non_secret_params_preserved():
    out = _redact_query("a=Botulinum%20toxin&b=botulism&max_hops=3")
    parsed = dict(parse_qsl(out or ""))
    assert parsed["a"] == "Botulinum toxin"
    assert parsed["b"] == "botulism"
    assert parsed["max_hops"] == "3"


def test_mixed_secret_and_plain():
    out = _redact_query("token=leak&limit=5") or ""
    parsed = dict(parse_qsl(out))
    assert parsed["token"] == "REDACTED"
    assert parsed["limit"] == "5"
    assert "leak" not in out


def test_empty_query_is_none():
    assert _redact_query("") is None


def _access_record(request_line: str):
    import logging

    from app.main import _RedactAccessLogFilter

    rec = logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 0,
        '%s - "%s %s HTTP/%s" %d', ("127.0.0.1", "GET", request_line, "1.1", 200), None,
    )
    _RedactAccessLogFilter().filter(rec)
    assert rec.args is not None
    return rec.args[2]


def test_access_log_filter_redacts_token():
    out = _access_record("/admin/audit?limit=1&token=leaky")
    assert out == "/admin/audit?limit=1&token=REDACTED"


def test_access_log_filter_leaves_plain_paths():
    assert _access_record("/search") == "/search"
    assert _access_record("/graph/connect?a=x&b=y") == "/graph/connect?a=x&b=y"
