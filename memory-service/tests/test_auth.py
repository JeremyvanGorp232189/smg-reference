"""Auth forms: bearer header and query-parameter token."""

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.auth import require_token
from app.config import settings


def make_request(header: str = "", query_token: str | None = None):
    request = MagicMock()
    request.headers = {"authorization": header} if header else {}
    request.query_params = {"token": query_token} if query_token else {}
    return request


@pytest.fixture(autouse=True)
def set_token(monkeypatch):
    monkeypatch.setattr(settings(), "root_token", "secret-token")


def test_bearer_header_accepted():
    assert require_token(make_request(header="Bearer secret-token")) == "root"


def test_query_token_accepted():
    assert require_token(make_request(query_token="secret-token")) == "root"


def test_header_wins_over_query():
    # a wrong header is rejected even when a valid query token is present
    with pytest.raises(HTTPException) as exc:
        require_token(make_request(header="Bearer wrong", query_token="secret-token"))
    assert exc.value.status_code == 403


def test_missing_token_is_401():
    with pytest.raises(HTTPException) as exc:
        require_token(make_request())
    assert exc.value.status_code == 401


def test_wrong_query_token_is_403():
    with pytest.raises(HTTPException) as exc:
        require_token(make_request(query_token="nope"))
    assert exc.value.status_code == 403