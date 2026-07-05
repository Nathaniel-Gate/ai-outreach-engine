"""Core data models shared across pipeline stages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List


def slugify(text: str) -> str:
    """Lowercase, hyphen-separated slug safe for filenames."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "unnamed"


@dataclass
class Lead:
    """A single prospect parsed from the input CSV."""

    first_name: str
    last_name: str
    email: str
    company: str
    job_title: str = ""
    website: str = ""
    industry: str = ""
    research_notes: List[str] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def slug(self) -> str:
        return slugify(f"{self.company}-{self.first_name}-{self.last_name}")


@dataclass
class ResearchBrief:
    """Everything the pipeline knows about a prospect's company.

    Facts must be verifiable statements gathered from the lead record or the
    company's own website. Downstream stages are only allowed to reference
    facts that appear here — that rule is enforced by the quality gate.
    """

    company: str
    facts: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)

    @property
    def has_facts(self) -> bool:
        return len(self.facts) > 0


@dataclass
class EmailDraft:
    """One generated email for one lead at one cadence step."""

    step: int
    template: str
    subject: str
    body: str
    generator: str  # "llm" or "template-fallback"

    @property
    def word_count(self) -> int:
        return len(self.body.split())


@dataclass
class QualityCheck:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class QualityReport:
    checks: List[QualityCheck] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def failed_checks(self) -> List[str]:
        return [c.name for c in self.checks if not c.passed]

    @property
    def status(self) -> str:
        return "pass" if self.passed else "needs_review"
