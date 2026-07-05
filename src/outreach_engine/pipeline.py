"""Pipeline orchestrator: ingest -> research -> personalise -> gate -> output."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from . import ingest, quality, research
from .config import Campaign, load_campaign
from .crm import SyncResult, get_crm_client
from .output import LeadOutput, write_outbox
from .personalize import select_generator

logger = logging.getLogger("outreach_engine")


@dataclass
class PipelineSummary:
    campaign: str
    generator: str
    leads_processed: int = 0
    leads_skipped: List[str] = field(default_factory=list)
    drafts_written: int = 0
    drafts_passed: int = 0
    drafts_needing_review: int = 0
    batch_dir: Optional[Path] = None
    crm_results: List[SyncResult] = field(default_factory=list)


def run_pipeline(
    campaign_path: str | Path,
    leads_path: str | Path,
    out_dir: str | Path = "outbox",
    offline: bool = False,
    force_fallback: bool = False,
    crm_name: str = "none",
    crm_live: bool = False,
) -> PipelineSummary:
    """Run the full pipeline for one campaign over one lead file."""
    campaign: Campaign = load_campaign(campaign_path)
    generator = select_generator(campaign, force_fallback=force_fallback)
    crm = get_crm_client(crm_name, live=crm_live)

    summary = PipelineSummary(campaign=campaign.name, generator=generator.name)
    logger.info("Campaign: %s | generator: %s | crm: %s%s",
                campaign.name, generator.name, crm.name,
                " (LIVE)" if crm_live else "")

    # Stage 1 — ingest
    ingested = ingest.load_leads(leads_path)
    summary.leads_skipped = ingested.skipped
    for reason in ingested.skipped:
        logger.warning("Skipped lead: %s", reason)

    outputs: List[LeadOutput] = []
    for lead in ingested.leads:
        # Stage 2 — research (degrades gracefully offline)
        brief = research.build_brief(lead, offline=offline)
        logger.info(
            "%s (%s): %d research fact(s) from %s",
            lead.company, lead.email, len(brief.facts),
            ", ".join(brief.sources) or "nowhere",
        )

        item = LeadOutput(lead=lead)
        for step in campaign.cadence:
            # Stage 3 — personalise
            draft = generator.generate(lead, brief, step.step, step.template)
            # Stage 4 — quality gate
            report = quality.evaluate(draft, brief, campaign)
            item.drafts.append(draft)
            item.reports.append(report)
            if report.passed:
                summary.drafts_passed += 1
            else:
                summary.drafts_needing_review += 1
                logger.warning(
                    "Draft flagged for review (%s step %d): %s",
                    lead.company, step.step, ", ".join(report.failed_checks),
                )
        outputs.append(item)
        summary.leads_processed += 1

    # Stage 5 — output
    summary.batch_dir = write_outbox(campaign, outputs, out_dir)
    summary.drafts_written = sum(len(o.drafts) for o in outputs)

    # Stage 5b — CRM sync (no-op unless enabled; dry-run unless --live)
    for item in outputs:
        result = crm.sync_lead(item.lead, item.drafts, item.reports)
        summary.crm_results.append(result)
        if result.action != "skipped":
            logger.info("CRM %s: %s (%s)", result.action, item.lead.email, result.detail)

    return summary
