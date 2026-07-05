"""Pipedrive CRM client.

Creates an organisation, a person, and a lead per prospect, then attaches
each reviewed draft as a note on the lead. Field names are the standard
Pipedrive API fields — no account-specific custom field keys are hardcoded.

Safety model:

* ``dry_run=True`` is the default. In dry-run mode the client builds every
  request payload and returns them in the SyncResult detail, but performs
  no network calls. This is deliberate: pushing half-reviewed drafts into a
  live CRM is the most expensive mistake this pipeline can make.
* Live mode requires an explicit ``dry_run=False`` *and* a
  ``PIPEDRIVE_API_TOKEN`` environment variable (or constructor argument).
"""

from __future__ import annotations

import json
import os
from typing import List, Optional

import requests

from ..models import EmailDraft, Lead, QualityReport
from .base import CRMClient, SyncResult

DEFAULT_BASE_URL = "https://api.pipedrive.com/v1"


class PipedriveCRM(CRMClient):
    name = "pipedrive"

    def __init__(
        self,
        api_token: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        dry_run: bool = True,
        timeout: float = 15.0,
    ) -> None:
        self.api_token = api_token or os.environ.get("PIPEDRIVE_API_TOKEN", "")
        self.base_url = base_url.rstrip("/")
        self.dry_run = dry_run
        self.timeout = timeout
        if not dry_run and not self.api_token:
            raise ValueError(
                "Live Pipedrive sync requested but no PIPEDRIVE_API_TOKEN is set. "
                "Run in dry-run mode or provide a token."
            )

    # -- payload builders (pure, easily testable) ---------------------------

    @staticmethod
    def build_payloads(
        lead: Lead, drafts: List[EmailDraft], reports: List[QualityReport]
    ) -> dict:
        return {
            "organization": {"name": lead.company},
            "person": {
                "name": lead.full_name,
                "email": [{"value": lead.email, "primary": True}],
                "job_title": lead.job_title,
            },
            "lead": {
                "title": f"{lead.company} - {lead.full_name} - {lead.job_title}".strip(" -"),
            },
            "notes": [
                {
                    "content": (
                        f"[step {draft.step} | {draft.template} | "
                        f"quality: {report.status}]\n"
                        f"Subject: {draft.subject}\n\n{draft.body}"
                    )
                }
                for draft, report in zip(drafts, reports)
            ],
        }

    # -- sync ---------------------------------------------------------------

    def sync_lead(
        self,
        lead: Lead,
        drafts: List[EmailDraft],
        reports: List[QualityReport],
    ) -> SyncResult:
        payloads = self.build_payloads(lead, drafts, reports)

        if self.dry_run:
            return SyncResult(
                lead_email=lead.email,
                action="dry-run",
                detail=json.dumps(payloads["lead"]),
            )

        try:
            org_id = self._post("organizations", payloads["organization"])["id"]
            person_payload = {**payloads["person"], "org_id": org_id}
            person_id = self._post("persons", person_payload)["id"]
            lead_payload = {
                **payloads["lead"],
                "person_id": person_id,
                "organization_id": org_id,
            }
            lead_id = self._post("leads", lead_payload)["id"]
            for note in payloads["notes"]:
                self._post("notes", {**note, "lead_id": lead_id})
        except requests.RequestException as exc:
            return SyncResult(lead_email=lead.email, action="error", detail=str(exc))

        return SyncResult(
            lead_email=lead.email, action="created", detail=f"lead_id={lead_id}"
        )

    def _post(self, resource: str, payload: dict) -> dict:
        response = requests.post(
            f"{self.base_url}/{resource}",
            params={"api_token": self.api_token},
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json().get("data")
        if not data:
            raise requests.RequestException(
                f"Pipedrive returned no data for {resource}"
            )
        return data
