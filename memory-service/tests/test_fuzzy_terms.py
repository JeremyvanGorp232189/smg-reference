from app.retrieval.lanes import FUZZY_MAX_TERMS, fuzzy_terms


def test_tech_entities_come_first():
    terms = fuzzy_terms("how does InsertCancelation work in memory_service")
    assert terms[0] == "InsertCancelation"
    assert "memory_service" in terms


def test_long_words_selected_and_capped():
    terms = fuzzy_terms("symptoms of vitamin deficiency in toddlers and infants")
    assert len(terms) <= FUZZY_MAX_TERMS
    assert "symptoms" in terms


def test_short_and_stop_words_skipped():
    assert fuzzy_terms("what is it for") == []
    assert "about" not in fuzzy_terms("what is this about anyway")


def test_case_insensitive_dedupe():
    terms = fuzzy_terms("Deployment deployment DEPLOYMENT runbook")
    assert len([t for t in terms if t.lower() == "deployment"]) == 1