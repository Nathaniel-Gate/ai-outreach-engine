"""Stage 4 — the quality gate.

Every draft is scored against a set of hard rules before it is written to
the outbox. A draft that fails any rule is not discarded — it is marked
``needs_review`` so a human sees exactly why it was flagged. The gate exists
because LLM output is probabilistic and cold email is reputation-critical:
one hallucinated claim or spam-filter trigger costs more than a hundred
good emails earn.

Rules:

1. body_length         — word count within campaign bounds.
2. subject_length      — subject present and within the character limit.
3. banned_phrases      — no spam cliches or AI filler in subject or body.
4. references_research — the body must reference at least one fact from the
                         research brief (personalisation is verifiable, not
                         claimed).
5. no_unverified_claims — every numeric claim in the body must be traceable
                          to a research fact or to the campaign's own copy.
"""

from __future__ import annotations

import re
from typing import Iterable, List

from .config import Campaign
from .models import EmailDraft, QualityCheck, QualityReport, ResearchBrief

# Phrases that either trip spam filters or mark an email as low-effort
# template output. Campaign files can extend this list; they cannot shrink it.
DEFAULT_BANNED_PHRASES = [
    "i hope this email finds you well",
    "hope this finds you well",
    "to whom it may concern",
    "just following up",
    "just checking in",
    "quick question",
    "i noticed",
    "i came across",
    "i saw that",
    "i stumbled upon",
    "revolutionary",
    "game-changing",
    "game changing",
    "cutting-edge",
    "cutting edge",
    "best-in-class",
    "synergy",
    "act now",
    "limited time offer",
    "risk-free",
    "no obligation",
    "buy now",
    "once in a lifetime",
    "money-back guarantee",
    "circle back",
    "touch base",
    "not sure if you saw my last email",
    "as per my previous email",
]

_STOPWORDS = {
    "about", "after", "again", "their", "there", "these", "those", "which",
    "while", "would", "could", "should", "being", "because", "during",
    "where", "other", "into", "over", "under", "with", "from", "that",
    "this", "have", "has", "the", "and", "for", "are", "was", "were",
}

_NUMBER_RE = re.compile(r"[£$€]\s?\d[\d,]*(?:\.\d+)?%?|\b\d[\d,]*(?:\.\d+)?%?")


def _significant_words(text: str) -> List[str]:
    words = re.findall(r"[a-z]{5,}", text.lower())
    return [w for w in words if w not in _STOPWORDS]


def references_research_fact(body: str, facts: Iterable[str]) -> bool:
    """True if the body demonstrably draws on at least one research fact.

    A fact counts as referenced when the body contains it verbatim, or
    contains at least three of its significant words (all of them, for
    short facts). This is deliberately strict: paraphrases that keep none
    of the fact's substance do not pass.
    """
    body_lower = body.lower()
    for fact in facts:
        fact_lower = fact.lower().strip().rstrip(".")
        if fact_lower and fact_lower in body_lower:
            return True
        sig = _significant_words(fact)
        if not sig:
            continue
        required = min(3, len(sig))
        hits = sum(1 for word in sig if word in body_lower)
        if hits >= required:
            return True
    return False


def _extract_numbers(text: str) -> List[str]:
    return [m.strip() for m in _NUMBER_RE.findall(text)]


def find_unverified_numbers(body: str, allowed_sources: str) -> List[str]:
    """Numeric claims in the body that appear in none of the allowed sources.

    Allowed sources are the research facts (claims about the prospect must
    come from research) plus the campaign's own configured copy (the sender
    may make claims about their own offer).
    """
    allowed = allowed_sources.lower()
    unverified = []
    for token in _extract_numbers(body):
        if token.lower() not in allowed:
            unverified.append(token)
    return unverified


def evaluate(
    draft: EmailDraft, brief: ResearchBrief, campaign: Campaign
) -> QualityReport:
    """Run every quality rule against one draft."""
    report = QualityReport()
    rules = campaign.quality

    # 1. Body length.
    wc = draft.word_count
    report.checks.append(
        QualityCheck(
            name="body_length",
            passed=rules.min_words <= wc <= rules.max_words,
            detail=f"{wc} words (allowed {rules.min_words}-{rules.max_words})",
        )
    )

    # 2. Subject length.
    subject = draft.subject.strip()
    report.checks.append(
        QualityCheck(
            name="subject_length",
            passed=0 < len(subject) <= rules.max_subject_length,
            detail=f"{len(subject)} chars (max {rules.max_subject_length})",
        )
    )

    # 3. Banned phrases.
    banned = DEFAULT_BANNED_PHRASES + campaign.banned_phrases
    haystack = f"{subject}\n{draft.body}".lower()
    found = sorted({p for p in banned if p in haystack})
    report.checks.append(
        QualityCheck(
            name="banned_phrases",
            passed=not found,
            detail=f"found: {found}" if found else "none found",
        )
    )

    # 4. Must reference a researched fact.
    if brief.has_facts:
        referenced = references_research_fact(draft.body, brief.facts)
        detail = "fact referenced" if referenced else "no research fact referenced"
    else:
        referenced = False
        detail = "no research facts available for this lead"
    report.checks.append(
        QualityCheck(name="references_research", passed=referenced, detail=detail)
    )

    # 5. No unverified numeric claims.
    allowed_sources = " ".join(brief.facts) + " " + campaign.allowed_claim_text
    unverified = find_unverified_numbers(draft.body, allowed_sources)
    report.checks.append(
        QualityCheck(
            name="no_unverified_claims",
            passed=not unverified,
            detail=(
                f"unverified numbers: {unverified}" if unverified else "all claims traceable"
            ),
        )
    )

    return report
