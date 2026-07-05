"""Stage 1 — lead ingestion tests."""

import pytest

from outreach_engine.ingest import load_leads, parse_research_notes
from outreach_engine.research import build_brief


def test_demo_leads_parse_cleanly(demo_leads_path):
    result = load_leads(demo_leads_path)
    assert len(result.leads) == 5
    assert result.skipped == []

    priya = result.leads[0]
    assert priya.full_name == "Priya Raman"
    assert priya.email == "priya.raman@acme-analytics.example"
    assert priya.company == "Acme Analytics Ltd"
    assert len(priya.research_notes) == 2
    assert priya.research_notes[0].startswith("Hiring for three")


def test_research_notes_split_on_semicolons():
    notes = parse_research_notes("Fact one; Fact two ;; Fact three")
    assert notes == ["Fact one", "Fact two", "Fact three"]
    assert parse_research_notes("") == []


def test_invalid_email_rows_are_skipped_not_fatal(tmp_path):
    csv_path = tmp_path / "leads.csv"
    csv_path.write_text(
        "first_name,last_name,email,company\n"
        "Good,Lead,good@example.test,Example Co\n"
        "Bad,Email,not-an-email,Broken Co\n"
        "NoCompany,Lead,x@example.test,\n",
        encoding="utf-8",
    )
    result = load_leads(csv_path)
    assert len(result.leads) == 1
    assert result.leads[0].email == "good@example.test"
    assert len(result.skipped) == 2


def test_missing_required_column_raises(tmp_path):
    csv_path = tmp_path / "leads.csv"
    csv_path.write_text("first_name,last_name\nA,B\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required column"):
        load_leads(csv_path)


def test_offline_brief_uses_csv_notes_only(demo_leads_path):
    lead = load_leads(demo_leads_path).leads[0]
    brief = build_brief(lead, offline=True)
    assert brief.has_facts
    assert brief.facts == lead.research_notes
    assert brief.sources == ["lead_record"]


def test_offline_brief_degrades_gracefully_with_no_notes(demo_leads_path):
    sofia = load_leads(demo_leads_path).leads[4]
    assert sofia.research_notes == []
    brief = build_brief(sofia, offline=True)
    assert not brief.has_facts  # pipeline continues; gate flags the draft
