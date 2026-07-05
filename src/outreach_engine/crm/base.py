"""CRM sync interface.

The pipeline talks to CRMs through this abstract interface so that:

* the core pipeline has zero knowledge of any specific vendor;
* every implementation supports a dry-run mode, and dry-run is the default —
  nothing ever writes to a live CRM unless explicitly asked to;
* adding a new CRM (HubSpot, Salesforce, ...) is one new module.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List

from ..models import EmailDraft, Lead, QualityReport


@dataclass
class SyncResult:
    lead_email: str
    action: str  # e.g. "dry-run", "created", "skipped", "error"
    detail: str = ""


class CRMClient(ABC):
    """One lead in, one SyncResult out. Implementations must be idempotent."""

    name: str = "abstract"

    @abstractmethod
    def sync_lead(
        self,
        lead: Lead,
        drafts: List[EmailDraft],
        reports: List[QualityReport],
    ) -> SyncResult:
        """Push one lead and its reviewed drafts to the CRM."""
        raise NotImplementedError


class NullCRM(CRMClient):
    """No-op client used when CRM sync is disabled (the default)."""

    name = "none"

    def sync_lead(self, lead, drafts, reports) -> SyncResult:
        return SyncResult(lead_email=lead.email, action="skipped", detail="CRM sync disabled")
