"""Stage 5 — output.

Writes every draft to the outbox as a Markdown file with a metadata header,
plus a single review.csv summarising the whole batch. Nothing is ever sent
from here: the outbox is the human-review surface. A person reads, edits,
approves — and only then does anything move toward a send tool or CRM.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from .config import Campaign
from .models import EmailDraft, Lead, QualityReport


@dataclass
class LeadOutput:
    """Everything produced for one lead: drafts plus their quality reports."""

    lead: Lead
    drafts: List[EmailDraft] = field(default_factory=list)
    reports: List[QualityReport] = field(default_factory=list)


def _draft_markdown(
    campaign: Campaign, lead: Lead, draft: EmailDraft, report: QualityReport,
    wait_days: int,
) -> str:
    failed = ", ".join(report.failed_checks) if report.failed_checks else "-"
    header = "\n".join(
        [
            "---",
            f"campaign: {campaign.name}",
            f"to: {lead.full_name} <{lead.email}>",
            f"company: {lead.company}",
            f"step: {draft.step} ({draft.template}, send +{wait_days} days)",
            f"subject: {draft.subject}",
            f"generator: {draft.generator}",
            f"quality: {report.status}",
            f"failed_checks: {failed}",
            "---",
        ]
    )
    return f"{header}\n\n{draft.body}\n"


def write_outbox(
    campaign: Campaign, outputs: List[LeadOutput], out_dir: str | Path
) -> Path:
    """Write draft .md files and review.csv. Returns the batch directory."""
    batch_dir = Path(out_dir) / campaign.slug
    batch_dir.mkdir(parents=True, exist_ok=True)

    wait_by_step = {c.step: c.wait_days for c in campaign.cadence}
    review_rows = []

    for index, item in enumerate(outputs, start=1):
        for draft, report in zip(item.drafts, item.reports):
            filename = f"{index:02d}-{item.lead.slug}-step{draft.step}.md"
            path = batch_dir / filename
            path.write_text(
                _draft_markdown(
                    campaign,
                    item.lead,
                    draft,
                    report,
                    wait_by_step.get(draft.step, 0),
                ),
                encoding="utf-8",
            )
            review_rows.append(
                {
                    "company": item.lead.company,
                    "contact": item.lead.full_name,
                    "email": item.lead.email,
                    "step": draft.step,
                    "subject": draft.subject,
                    "status": report.status,
                    "failed_checks": "; ".join(report.failed_checks),
                    "generator": draft.generator,
                    "draft_file": filename,
                }
            )

    review_path = batch_dir / "review.csv"
    with open(review_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "company", "contact", "email", "step", "subject",
                "status", "failed_checks", "generator", "draft_file",
            ],
        )
        writer.writeheader()
        writer.writerows(review_rows)

    return batch_dir
