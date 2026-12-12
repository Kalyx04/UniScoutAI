from uniscout.agents.prompts import SCALAR_FIELDS
from uniscout.pipeline.links import select_links
from uniscout.validation.evidence import (normalise_value, quote_in_source,
                                          validate_extraction)

SRC = "The Master's in Computer Science lasts 2 years.\nTuition fee: EUR 20,000 per year."


def payload(**kw):
    p = {f: None for f in SCALAR_FIELDS}
    p.update(field_evidence=[], related_links=[])
    p.update(kw)
    return p


def test_placeholders_are_missing():
    for v in ("null", "N/A", " not found ", "", None, "-", "Not specified on this page"):
        assert normalise_value(v) is None


def test_missing_never_verified():
    r = validate_extraction(payload(tuition_fee="null"), "https://a.edu/x", source_text=SRC)
    assert r["field_states"]["tuition_fee"] == "not_found"
    assert r["overall_status"] == "needs_review"


def test_quote_must_be_in_source():
    assert quote_in_source("lasts   2 years", SRC)
    assert not quote_in_source("lasts 5 years", SRC)
    assert quote_in_source("Tuition fee ... per year", SRC)


def test_verified_and_mismatch():
    p = payload(duration="2 years", tuition_fee="EUR 25,000",
                programme_name="Computer Science", institution_name="A Uni",
                field_evidence=[
                    {"field_name": "duration", "field_value": "2 years",
                     "evidence_quote": "lasts 2 years", "confidence": 0.95},
                    {"field_name": "tuition_fee", "field_value": "EUR 25,000",
                     "evidence_quote": "Tuition fee: EUR 25,000", "confidence": 0.99},
                    {"field_name": "programme_name", "field_value": "Computer Science",
                     "evidence_quote": "Master's in Computer Science", "confidence": 0.9},
                    {"field_name": "institution_name", "field_value": "A Uni",
                     "evidence_quote": "A Uni", "confidence": 0.9}])
    r = validate_extraction(p, "https://a.edu/x", source_text=SRC)
    assert r["field_states"]["duration"] == "verified"
    assert r["field_states"]["tuition_fee"] == "needs_review"  # quote not in page
    assert r["field_states"]["institution_name"] == "needs_review"
    assert r["overall_status"] == "needs_review"


def test_low_confidence_and_no_evidence():
    p = payload(duration="2 years", city_campus="Enschede",
                field_evidence=[{"field_name": "duration", "field_value": "2 years",
                                 "evidence_quote": "lasts 2 years", "confidence": 0.4}])
    r = validate_extraction(p, "https://a.edu/x", source_text=SRC)
    assert r["field_states"]["duration"] == "needs_review"
    assert r["field_states"]["city_campus"] == "needs_review"


def test_select_links():
    links = [{"url": "https://a.edu/en/tuition-fees", "text": "Tuition fees"},
             {"url": "https://a.edu/en/news", "text": "News"},
             {"url": "https://facebook.com/a", "text": "apply"},
             {"url": "https://a.edu/apply", "text": "How to apply"}]
    got = select_links(links, "https://a.edu/en/x", [], [], 5)
    assert got[0] == "https://a.edu/apply" or "tuition" in got[0]
    assert all("facebook" not in g and "news" not in g for g in got)


def test_notion_properties_only_for_existing_columns():
    from uniscout.integrations.notion.setup import build_properties
    f = {k: {"value": None, "state": "not_found"} for k in SCALAR_FIELDS}
    f["programme_name"] = {"value": "MSc CS", "state": "verified"}
    f["institution_name"] = {"value": "A Uni", "state": "verified"}
    f["duration"] = {"value": "2 years", "state": "verified"}
    rec = {"fields": f, "sources": ["https://a.edu/x"], "overall_status": "verified"}
    props = build_properties(rec, "Poland", {"Title": "title", "Duration": "rich_text",
                                             "Country": "select"})
    assert set(props) == {"Title", "Duration", "Country"}
