"""The dashboard exposes the knowledge-graph features, not only search."""

from app.ui import DASHBOARD_HTML


def test_dashboard_renders():
    assert DASHBOARD_HTML.startswith("<!doctype html>")
    assert "</html>" in DASHBOARD_HTML


def test_dashboard_exposes_graph_features():
    # the knowledge graph was invisible in the UI; these guard against that
    for token in ("Knowledge graph", "/graph/entity/", "/graph/connect", "Explore",
                  "Connect"):
        assert token in DASHBOARD_HTML, f"dashboard missing {token!r}"


def test_dashboard_still_has_search_and_provenance():
    for token in ("/search", "/admin/provenance/", "/admin/audit"):
        assert token in DASHBOARD_HTML


def test_entity_noise_filter():
    from app.extraction import _is_meaningful_entity

    assert not _is_meaningful_entity("2016")
    assert not _is_meaningful_entity("25304")
    assert not _is_meaningful_entity("1.08")
    assert not _is_meaningful_entity("A")
    assert not _is_meaningful_entity("August 21")
    assert not _is_meaningful_entity("February 2, 2012")
    assert not _is_meaningful_entity("12/31/2020")
    # a whole title/sentence is an extraction slip, not an entity node
    assert not _is_meaningful_entity(
        "Lines Composed a Few Miles above Tintern Abbey, on Revisiting the Banks of the Wye"
    )
    assert _is_meaningful_entity("US")
    assert _is_meaningful_entity("Botulinum toxin")
    assert _is_meaningful_entity("Rio 2016")
    assert _is_meaningful_entity("August Wilson")
