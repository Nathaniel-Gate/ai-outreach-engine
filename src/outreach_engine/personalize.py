"""Stage 3 — personalisation.

Two interchangeable generators produce email drafts:

* ``LLMGenerator`` — calls the Anthropic API (Claude) with a configurable
  prompt template. Used automatically when credentials are available.
* ``TemplateGenerator`` — a deterministic, offline fallback that composes
  the email from campaign copy plus the strongest research fact. It exists
  so the pipeline (and its tests, demos, and CI) run end-to-end with no API
  key, and so the repo can show committed example output.

Both generators write to the same structure: the email opens with a
company-specific observation drawn from the research brief, ties it to the
campaign's value proposition, adds social proof, and closes with a
low-friction call to action. That structure — verifiable observation before
any pitch — is the core of the system.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import List, Optional

from .config import Campaign
from .models import EmailDraft, Lead, ResearchBrief

FALLBACK_GENERATOR_NAME = "template-fallback"
LLM_GENERATOR_NAME = "llm"


# ---------------------------------------------------------------------------
# Prompt template handling
# ---------------------------------------------------------------------------

def render_prompt(template_text: str, variables: dict) -> str:
    """Substitute {placeholder} tokens without str.format (markdown-safe)."""
    rendered = template_text
    for key, value in variables.items():
        rendered = rendered.replace("{" + key + "}", str(value))
    return rendered


def build_prompt(
    campaign: Campaign, lead: Lead, brief: ResearchBrief, template_name: str
) -> str:
    template_path = Path(campaign.prompts_dir) / f"{template_name}.md"
    template_text = template_path.read_text(encoding="utf-8")

    facts_block = (
        "\n".join(f"- {fact}" for fact in brief.facts)
        if brief.has_facts
        else "(no verified facts available — do not invent any)"
    )
    tone_block = "\n".join(f"- {rule}" for rule in campaign.tone_rules)

    return render_prompt(
        template_text,
        {
            "sender_name": campaign.sender.name,
            "sender_role": campaign.sender.role,
            "sender_company": campaign.sender.company,
            "sender_signoff": campaign.sender.signoff,
            "value_prop": campaign.value_prop,
            "social_proof": campaign.social_proof,
            "call_to_action": campaign.call_to_action,
            "tone_rules": tone_block,
            "lead_first_name": lead.first_name,
            "lead_full_name": lead.full_name,
            "lead_job_title": lead.job_title,
            "lead_company": lead.company,
            "lead_industry": lead.industry,
            "research_facts": facts_block,
            "min_words": campaign.quality.min_words,
            "max_words": campaign.quality.max_words,
        },
    )


def parse_llm_response(text: str) -> tuple[str, str]:
    """Split model output into (subject, body). Expects 'Subject: ...' first."""
    lines = text.strip().splitlines()
    subject = ""
    body_lines: List[str] = []
    for i, line in enumerate(lines):
        if line.lower().startswith("subject:"):
            subject = line.split(":", 1)[1].strip()
            body_lines = lines[i + 1 :]
            break
    else:
        body_lines = lines
    return subject, "\n".join(body_lines).strip()


# ---------------------------------------------------------------------------
# LLM generator (Anthropic API)
# ---------------------------------------------------------------------------

class LLMGenerator:
    """Drafts emails with Claude via the Anthropic API."""

    name = LLM_GENERATOR_NAME

    def __init__(self, campaign: Campaign, client=None):
        self.campaign = campaign
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client

    @staticmethod
    def is_available() -> bool:
        """Cheap preflight: SDK installed and an API key present."""
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return False
        try:
            import anthropic  # noqa: F401
        except ImportError:
            return False
        return True

    def generate(
        self, lead: Lead, brief: ResearchBrief, step: int, template_name: str
    ) -> EmailDraft:
        prompt = build_prompt(self.campaign, lead, brief, template_name)
        response = self.client.messages.create(
            model=self.campaign.model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        subject, body = parse_llm_response(text)
        return EmailDraft(
            step=step,
            template=template_name,
            subject=subject,
            body=body,
            generator=self.name,
        )


# ---------------------------------------------------------------------------
# Deterministic template fallback
# ---------------------------------------------------------------------------

def _variant(seed: str, options: List[str]) -> str:
    """Pick one option deterministically per lead (stable across runs)."""
    digest = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16)
    return options[digest % len(options)]


def _lower_first(text: str) -> str:
    return text[0].lower() + text[1:] if text else text


class TemplateGenerator:
    """Offline, deterministic draft generator.

    Composes the draft from campaign copy and the first research fact.
    Output is designed to satisfy the same quality gate the LLM output is
    held to, so the fallback path is a genuine (if less fluent) substitute
    rather than a stub.
    """

    name = FALLBACK_GENERATOR_NAME

    def __init__(self, campaign: Campaign):
        self.campaign = campaign

    def generate(
        self, lead: Lead, brief: ResearchBrief, step: int, template_name: str
    ) -> EmailDraft:
        if template_name == "follow_up":
            subject, body = self._follow_up(lead, brief)
        else:
            subject, body = self._first_touch(lead, brief)
        return EmailDraft(
            step=step,
            template=template_name,
            subject=subject,
            body=body,
            generator=self.name,
        )

    # -- internals ---------------------------------------------------------

    def _signature(self) -> str:
        sender = self.campaign.sender
        parts = [f"{sender.signoff},", sender.name]
        if sender.role and sender.company:
            parts.append(f"{sender.role}, {sender.company}")
        elif sender.company:
            parts.append(sender.company)
        return "\n".join(parts)

    def _fact_sentence(self, lead: Lead, brief: ResearchBrief) -> str:
        if not brief.has_facts:
            return (
                f"Teams in {lead.industry or 'your sector'} keep telling us the "
                "same thing: the manual work is growing faster than the headcount."
            )
        fact = _lower_first(brief.facts[0].rstrip("."))
        opener = _variant(
            lead.email + "opener",
            [
                f"Writing because of one specific thing about {lead.company}: {fact}.",
                f"Getting in touch because one detail about {lead.company} stood out: {fact}.",
                f"Reaching out because of something specific at {lead.company}: {fact}.",
            ],
        )
        return opener

    def _first_touch_subject(self, lead: Lead) -> str:
        c = self.campaign
        return _variant(
            lead.email + "subject1",
            [
                f"{c.sender.company} x {lead.company}: an introduction",
                f"A note for {lead.company}",
                f"Introduction from {c.sender.company}",
            ],
        )

    def _first_touch(self, lead: Lead, brief: ResearchBrief) -> tuple[str, str]:
        c = self.campaign
        subject = self._first_touch_subject(lead)
        body = "\n\n".join(
            [
                f"Hi {lead.first_name},",
                f"My name is {c.sender.name}, {c.sender.role} at "
                f"{c.sender.company}. {self._fact_sentence(lead, brief)} That is "
                "usually the point where the way a team works starts to matter "
                "more than how hard it works.",
                f"{c.value_prop} {c.social_proof}",
                c.call_to_action,
                self._signature(),
            ]
        )
        return subject, body

    def _follow_up(self, lead: Lead, brief: ResearchBrief) -> tuple[str, str]:
        c = self.campaign
        # Threads onto the first touch: same subject, "Re:" prefix.
        subject = f"Re: {self._first_touch_subject(lead)}"
        body = "\n\n".join(
            [
                f"Hi {lead.first_name},",
                "I wrote to you last week and wanted to add one thought rather "
                f"than repeat myself. {self._fact_sentence(lead, brief)} In our "
                "experience that is exactly the moment a short conversation is "
                "most useful, before decisions get locked in.",
                f"{c.value_prop} {c.social_proof}",
                c.call_to_action,
                self._signature(),
            ]
        )
        return subject, body


def select_generator(
    campaign: Campaign, force_fallback: bool = False, client=None
):
    """Pick the LLM generator when credentials exist, else the fallback."""
    if not force_fallback and LLMGenerator.is_available():
        return LLMGenerator(campaign, client=client)
    return TemplateGenerator(campaign)
