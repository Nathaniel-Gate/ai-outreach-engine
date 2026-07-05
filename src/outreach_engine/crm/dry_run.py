"""Dry-run CRM client — logs what *would* be synced, writes nothing."""

from __future__ import annotations

import json
from typing import List

from ..models import EmailDraft, Lead, QualityReport
from .base import CRMClient, SyncResult


class DryRunCRM(CRMClient):
    """Records the exact payloads a live sync would send.

    Useful for reviewing a batch before pointing the pipeline at a real
    CRM, and as the reference behaviour every real client's ``dry_run=True``
    mode must match.
    """

    name = "dry-run"

    def __init__(self) -> None:
        self.recorded: List[dict] = []

    def sync_lead(
        self,
        lead: Lead,
        drafts: List[EmailDraft],
        reports: List[QualityReport],
    ) -> SyncResult:
        payload = {
            "organization": {"name": lead.company, "website": lead.website},
            "person": {
                "name": lead.full_name,
                "email": lead.email,
                "job_title": lead.job_title,
            },
            "lead": {
                "title": f"{lead.company} - {lead.full_name} - {lead.job_title}",
            },
            "notes": [
                {
                    "step": draft.step,
                    "subject": draft.subject,
                    "quality": report.status,
                    "body_preview": draft.body[:120],
                }
                for draft, report in zip(drafts, reports)
            ],
        }
        self.recorded.append(payload)
        return SyncResult(
            lead_email=lead.email,
            action="dry-run",
            detail=json.dumps(payload["lead"]),
        )
