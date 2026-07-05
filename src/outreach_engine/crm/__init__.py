"""CRM integrations, all behind the CRMClient interface (dry-run by default)."""

from .base import CRMClient, NullCRM, SyncResult
from .dry_run import DryRunCRM
from .pipedrive import PipedriveCRM


def get_crm_client(name: str, live: bool = False) -> CRMClient:
    """Factory. ``live=True`` is required for any real write to a CRM."""
    if name in ("none", "", None):
        return NullCRM()
    if name == "dry-run":
        return DryRunCRM()
    if name == "pipedrive":
        return PipedriveCRM(dry_run=not live)
    raise ValueError(f"Unknown CRM client: {name!r}")


__all__ = [
    "CRMClient",
    "NullCRM",
    "SyncResult",
    "DryRunCRM",
    "PipedriveCRM",
    "get_crm_client",
]
