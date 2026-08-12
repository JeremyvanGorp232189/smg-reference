"""SearchRequest validation guards (input-bounding, no database needed)."""

import pytest
from pydantic import ValidationError

from app.main import SearchRequest


def test_blank_query_rejected():
    # min_length=1 admits all-whitespace; a blank query has no meaning
    with pytest.raises(ValidationError):
        SearchRequest(query="   ")


def test_overlong_query_rejected():
    # bounds worst-case lane cost against a multi-thousand-term query
    with pytest.raises(ValidationError):
        SearchRequest(query="x " * 3000)


def test_normal_query_accepted():
    req = SearchRequest(query="vitamin d deficiency")
    assert req.query == "vitamin d deficiency"
    assert req.top_k == 15


def test_out_of_range_params_rejected():
    with pytest.raises(ValidationError):
        SearchRequest(query="ok", min_cosine=1.5)
    with pytest.raises(ValidationError):
        SearchRequest(query="ok", top_k=999)


def test_unknown_lane_rejected():
    # a typo'd lane must fail loudly, not be silently dropped
    with pytest.raises(ValidationError):
        SearchRequest(query="ok", lanes=["vector", "typo"])
    # the real lanes are accepted, and None (default: all) is fine
    assert SearchRequest(query="ok", lanes=["vector", "graph"]).lanes == ["vector", "graph"]
    assert SearchRequest(query="ok").lanes is None


def test_ingest_bounds_document_size():
    from app.main import MAX_DOCUMENT_CHARS, BatchDoc, IngestRequest

    # a normal document is accepted
    IngestRequest(filename="n.txt", content="a note")
    BatchDoc(filename="n.txt", content="a note")
    # an over-large document is rejected before it reaches chunking/embedding
    huge = "x" * (MAX_DOCUMENT_CHARS + 1)
    with pytest.raises(ValidationError):
        IngestRequest(filename="big.txt", content=huge)
    with pytest.raises(ValidationError):
        BatchDoc(filename="big.txt", content=huge)
