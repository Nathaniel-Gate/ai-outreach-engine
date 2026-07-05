"""Stage 2 — research / enrichment.

Builds a ResearchBrief for each lead. Facts come from two places:

1. The ``research_notes`` column of the lead CSV (manually curated facts —
   the highest-quality source).
2. The company's own public website: the page title, meta description, and
   top headings are extracted as low-cost supplementary facts.

The stage degrades gracefully: if the network is unavailable, the site is
down, or ``offline=True`` is passed, the brief simply contains whatever the
CSV provided. A lead with zero facts still flows through the pipeline — the
quality gate will flag its drafts for human review rather than letting an
unpersonalised email through silently.
"""

from __future__ import annotations

from html.parser import HTMLParser
from typing import List

import requests

from .models import Lead, ResearchBrief

USER_AGENT = "ai-outreach-engine/1.0 (+research stage; contact: repo owner)"
MAX_FACTS = 8
MAX_FACT_LENGTH = 220


class _SiteSummaryParser(HTMLParser):
    """Minimal HTML parser: pulls title, meta description, and h1/h2 text."""

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.description = ""
        self.headings: List[str] = []
        self._in_title = False
        self._in_heading = False
        self._heading_buffer: List[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in ("h1", "h2"):
            self._in_heading = True
            self._heading_buffer = []
        elif tag == "meta":
            attr_map = dict(attrs)
            if attr_map.get("name", "").lower() == "description":
                self.description = (attr_map.get("content") or "").strip()

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("h1", "h2") and self._in_heading:
            self._in_heading = False
            text = " ".join("".join(self._heading_buffer).split())
            if text:
                self.headings.append(text)

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._in_heading:
            self._heading_buffer.append(data)


def _normalise_url(website: str) -> str:
    if website.startswith(("http://", "https://")):
        return website
    return f"https://{website}"


def fetch_site_facts(website: str, timeout: float = 8.0) -> List[str]:
    """Fetch a company homepage and extract candidate facts.

    Returns an empty list on any failure — the pipeline never crashes
    because a prospect's website is unreachable.
    """
    try:
        response = requests.get(
            _normalise_url(website),
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
        )
        response.raise_for_status()
    except requests.RequestException:
        return []

    parser = _SiteSummaryParser()
    try:
        parser.feed(response.text)
    except Exception:  # malformed HTML should never take the pipeline down
        return []

    facts: List[str] = []
    title = " ".join(parser.title.split())
    if title:
        facts.append(f"The company website is titled: {title}")
    if parser.description:
        facts.append(f"The site describes itself as: {parser.description}")
    for heading in parser.headings[:3]:
        facts.append(f"A headline on their site reads: {heading}")

    return [f[:MAX_FACT_LENGTH] for f in facts]


def build_brief(lead: Lead, offline: bool = False, timeout: float = 8.0) -> ResearchBrief:
    """Combine curated CSV notes with live website facts into one brief."""
    facts: List[str] = list(lead.research_notes)
    sources: List[str] = ["lead_record"] if facts else []

    if not offline and lead.website:
        site_facts = fetch_site_facts(lead.website, timeout=timeout)
        if site_facts:
            facts.extend(site_facts)
            sources.append("company_website")

    # De-duplicate while preserving order.
    seen = set()
    unique_facts = []
    for fact in facts:
        key = fact.lower()
        if key not in seen:
            seen.add(key)
            unique_facts.append(fact)

    return ResearchBrief(
        company=lead.company,
        facts=unique_facts[:MAX_FACTS],
        sources=sources,
    )
