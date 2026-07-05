"""Stage 3 — deterministic template fallback tests.

The fallback is not a stub: its output must clear the same quality gate the
LLM output is held to, and it must be byte-for-byte deterministic so the
committed sample output stays stable.
"""

from outreach_engine.ingest import load_leads
from outreach_engine.personalize import TemplateGenerator, select_generator
from outreach_engine.quality import evaluate
from outreach_engine.research import build_brief


def test_fallback_is_deterministic(demo_campaign, demo_leads_path):
    lead = load_leads(demo_leads_path).leads[0]
    brief = build_brief(lead, offline=True)
    gen = TemplateGenerator(demo_campaign)

    a = gen.generate(lead, brief, 1, "first_touch")
    b = gen.generate(lead, brief, 1, "first_touch")
    assert (a.subject, a.body) == (b.subject, b.body)


def test_fallback_references_the_research_fact(demo_campaign, demo_leads_path):
    lead = load_leads(demo_leads_path).leads[0]
    brief = build_brief(lead, offline=True)
    draft = TemplateGenerator(demo_campaign).generate(lead, brief, 1, "first_touch")
    assert "hiring for three backend engineering roles" in draft.body.lower()


def test_fallback_passes_quality_gate_for_all_leads_with_facts(
    demo_campaign, demo_leads_path
):
    gen = TemplateGenerator(demo_campaign)
    for lead in load_leads(demo_leads_path).leads:
        brief = build_brief(lead, offline=True)
        for step, template in ((1, "first_touch"), (2, "follow_up")):
            draft = gen.generate(lead, brief, step, template)
            report = evaluate(draft, brief, demo_campaign)
            if brief.has_facts:
                assert report.passed, (
                    f"{lead.company} step {step} failed: {report.failed_checks}"
                )
            else:
                # No research facts: the draft must be flagged, not silently sent.
                assert report.failed_checks == ["references_research"]


def test_fallback_handles_lead_with_no_facts(demo_campaign, demo_leads_path):
    sofia = load_leads(demo_leads_path).leads[4]
    brief = build_brief(sofia, offline=True)
    draft = TemplateGenerator(demo_campaign).generate(sofia, brief, 1, "first_touch")
    assert sofia.first_name in draft.body
    assert draft.subject  # still produces a complete draft for human review


def test_generator_selection_falls_back_without_api_key(
    demo_campaign, monkeypatch
):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    gen = select_generator(demo_campaign)
    assert isinstance(gen, TemplateGenerator)


def test_follow_up_differs_from_first_touch(demo_campaign, demo_leads_path):
    lead = load_leads(demo_leads_path).leads[1]
    brief = build_brief(lead, offline=True)
    gen = TemplateGenerator(demo_campaign)
    first = gen.generate(lead, brief, 1, "first_touch")
    second = gen.generate(lead, brief, 2, "follow_up")
    assert first.body != second.body
    assert second.subject.startswith("Re:")
