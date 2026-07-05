"""Campaign configuration loaded from a YAML file.

A campaign definition captures everything about *what* is being sent —
value proposition, sender persona, tone rules, quality thresholds, and the
follow-up cadence — so the pipeline code stays generic and reusable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List

import yaml

DEFAULT_MODEL = "claude-sonnet-5"


@dataclass
class Sender:
    name: str
    role: str = ""
    company: str = ""
    signoff: str = "Best"


@dataclass
class QualityRules:
    min_words: int = 60
    max_words: int = 170
    max_subject_length: int = 80


@dataclass
class CadenceStep:
    step: int
    template: str
    wait_days: int = 0


@dataclass
class Campaign:
    name: str
    sender: Sender
    value_prop: str
    social_proof: str
    call_to_action: str
    tone_rules: List[str] = field(default_factory=list)
    banned_phrases: List[str] = field(default_factory=list)
    quality: QualityRules = field(default_factory=QualityRules)
    cadence: List[CadenceStep] = field(default_factory=list)
    model: str = DEFAULT_MODEL
    prompts_dir: Path = Path("prompts")

    @property
    def slug(self) -> str:
        from .models import slugify

        return slugify(self.name)

    @property
    def allowed_claim_text(self) -> str:
        """Text the sender is allowed to make claims from (their own copy)."""
        return " ".join(
            [self.value_prop, self.social_proof, self.call_to_action]
        )


def load_campaign(path: str | Path) -> Campaign:
    """Load and validate a campaign YAML file."""
    path = Path(path)
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    if not isinstance(raw, dict):
        raise ValueError(f"Campaign file {path} is not a YAML mapping")

    for key in ("name", "sender", "value_prop", "call_to_action"):
        if key not in raw:
            raise ValueError(f"Campaign file {path} is missing required key: {key!r}")

    sender_raw = raw["sender"]
    sender = Sender(
        name=sender_raw["name"],
        role=sender_raw.get("role", ""),
        company=sender_raw.get("company", ""),
        signoff=sender_raw.get("signoff", "Best"),
    )

    quality_raw = raw.get("quality", {}) or {}
    quality = QualityRules(
        min_words=int(quality_raw.get("min_words", 60)),
        max_words=int(quality_raw.get("max_words", 170)),
        max_subject_length=int(quality_raw.get("max_subject_length", 80)),
    )

    cadence = [
        CadenceStep(
            step=int(item["step"]),
            template=str(item["template"]),
            wait_days=int(item.get("wait_days", 0)),
        )
        for item in raw.get("cadence", [{"step": 1, "template": "first_touch"}])
    ]

    # prompts_dir is resolved relative to the campaign file, falling back to
    # the repository's top-level prompts/ directory.
    prompts_dir = Path(raw.get("prompts_dir", "prompts"))
    if not prompts_dir.is_absolute():
        candidate = path.parent / prompts_dir
        if not candidate.is_dir():
            candidate = path.parent.parent / prompts_dir
        prompts_dir = candidate

    return Campaign(
        name=raw["name"],
        sender=sender,
        value_prop=raw["value_prop"].strip(),
        social_proof=raw.get("social_proof", "").strip(),
        call_to_action=raw["call_to_action"].strip(),
        tone_rules=list(raw.get("tone_rules", [])),
        banned_phrases=[p.lower() for p in raw.get("banned_phrases", [])],
        quality=quality,
        cadence=cadence,
        model=raw.get("model", DEFAULT_MODEL),
        prompts_dir=prompts_dir,
    )
