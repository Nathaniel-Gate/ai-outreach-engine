"""Stage 4 — quality gate tests."""

from outreach_engine.models import EmailDraft, ResearchBrief
from outreach_engine.quality import evaluate, find_unverified_numbers

FACTS = [
    "Hiring for three backend engineering roles",
    "Recently launched a self-serve dashboard product called Acme Pulse",
]


def make_draft(body: str, subject: str = "Acme Analytics: an introduction") -> EmailDraft:
    return EmailDraft(step=1, template="first_touch", subject=subject, body=body, generator="test")


def make_brief(facts=None) -> ResearchBrief:
    return ResearchBrief(company="Acme Analytics Ltd", facts=FACTS if facts is None else facts)


GOOD_BODY = (
    "Hi Priya,\n\n"
    "Writing because of one specific thing about Acme Analytics: you are "
    "hiring for three backend engineering roles. That is usually the point "
    "where the way a team works starts to matter more than how hard it works.\n\n"
    "We help operations-heavy teams automate the manual reporting work that "
    "quietly eats their week, without adding headcount or replacing the tools "
    "they already use. We currently work with a small group of B2B teams and "
    "the response so far has been strong.\n\n"
    "Would a short call in the next week or two be useful?\n\n"
    "Best,\nAlex Morgan"
)


def failed(report):
    return set(report.failed_checks)


def test_good_draft_passes_every_check(demo_campaign):
    report = evaluate(make_draft(GOOD_BODY), make_brief(), demo_campaign)
    assert report.passed, report.failed_checks
    assert report.status == "pass"


def test_too_short_body_fails_length(demo_campaign):
    report = evaluate(make_draft("Hi Priya, call me?"), make_brief(), demo_campaign)
    assert "body_length" in failed(report)


def test_missing_subject_fails(demo_campaign):
    report = evaluate(make_draft(GOOD_BODY, subject=""), make_brief(), demo_campaign)
    assert "subject_length" in failed(report)


def test_banned_spam_phrase_is_caught(demo_campaign):
    body = GOOD_BODY.replace("Hi Priya,", "Hi Priya, I hope this email finds you well.")
    report = evaluate(make_draft(body), make_brief(), demo_campaign)
    assert "banned_phrases" in failed(report)


def test_campaign_specific_banned_phrase_is_caught(demo_campaign):
    body = GOOD_BODY.replace("Would a short call", "We are world-class. Would a short call")
    report = evaluate(make_draft(body), make_brief(), demo_campaign)
    assert "banned_phrases" in failed(report)


def test_draft_ignoring_research_is_flagged(demo_campaign):
    generic = (
        "Hi Priya,\n\n"
        "Companies everywhere want better outcomes and stronger growth. Many "
        "leaders are searching for smarter ways to run their business day to "
        "day and month to month across every single department they manage.\n\n"
        "We help operations-heavy teams automate manual reporting work without "
        "adding headcount, and our clients have responded strongly to this "
        "approach over recent months of working together.\n\n"
        "Would a short call in the next week or two be useful?\n\n"
        "Best,\nAlex Morgan"
    )
    report = evaluate(make_draft(generic), make_brief(), demo_campaign)
    assert "references_research" in failed(report)


def test_lead_with_no_facts_always_needs_review(demo_campaign):
    report = evaluate(make_draft(GOOD_BODY), make_brief(facts=[]), demo_campaign)
    assert "references_research" in failed(report)
    assert report.status == "needs_review"


def test_unverified_numeric_claim_is_caught(demo_campaign):
    body = GOOD_BODY.replace(
        "That is usually the point",
        "Teams like yours typically save 40% within 90 days. That is usually the point",
    )
    report = evaluate(make_draft(body), make_brief(), demo_campaign)
    assert "no_unverified_claims" in failed(report)


def test_number_present_in_research_fact_is_allowed(demo_campaign):
    facts = ["Raised a 12m GBP funding round", "Hiring for three backend engineering roles"]
    body = GOOD_BODY.replace(
        "you are hiring for three backend engineering roles",
        "you raised a 12m GBP funding round and are hiring for three backend engineering roles",
    )
    report = evaluate(make_draft(body), make_brief(facts=facts), demo_campaign)
    assert "no_unverified_claims" not in failed(report)


def test_find_unverified_numbers_helper():
    assert find_unverified_numbers("save 40% and £5,000", "no numbers here") == ["40%", "£5,000"]
    assert find_unverified_numbers("save 40%", "documented 40% saving") == []
