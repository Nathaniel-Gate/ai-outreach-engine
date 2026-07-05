from pathlib import Path

import pytest

from outreach_engine.config import Campaign, load_campaign

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = REPO_ROOT / "examples"


@pytest.fixture(scope="session")
def demo_campaign() -> Campaign:
    return load_campaign(EXAMPLES / "demo_campaign.yaml")


@pytest.fixture(scope="session")
def demo_leads_path() -> Path:
    return EXAMPLES / "demo_leads.csv"
